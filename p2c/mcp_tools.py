"""Outils MCP communs au serveur local (stdio) et au serveur distant (HTTP + OAuth).

Le serveur fournit une fonction ``account_of(ctx)`` qui renvoie le compte de l'appelant ;
en local c'est toujours « local ».
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

import anyio

from . import analysis as A
from .project import Project, list_projects, project_prefix, slug
from .storage import Store

try:  # SDK MCP 2.x
    from mcp.server.mcpserver import Context, Image
    from mcp.server.mcpserver import MCPServer as Server
except ImportError:  # SDK MCP 1.x
    from mcp.server.fastmcp import Context, FastMCP as Server, Image  # type: ignore

GUIDE = (Path(__file__).resolve().parent / "modeling_guide.md")

INSTRUCTIONS = """\
photo-to-cad : projets de photos prises dans une boîte de capture à mires ChArUco, pour modéliser l'objet en CAO.
Toutes les cotes sont en mm dans le repère de la boîte : origine coin intérieur avant-gauche du fond, X droite,
Y vers l'arrière, Z vers le haut ; l'objet est posé sur le fond (z = 0).
Démarche : list_projects -> get_project -> analyze_project (poses) -> view_photo / rectify_plane pour voir ->
measure_points (triangulation sur 2 vues ou plus) ou measure_on_plane -> confirmer les cotes avec l'utilisateur ->
get_modeling_guide pour écrire le script Fusion 360 paramétrique. Toujours donner u, v en pixels de l'image ORIGINALE
(graduations magenta) et zoomer avec zoom_photo pour pointer un coin au pixel près."""


def _img(data: bytes, fmt: str) -> Image:
    return Image(data=data, format=fmt)


def build_server(store_of: Callable[[], Store], account_of: Callable[[Any], str], *, name: str = "photo-to-cad",
                 local_import: Callable[[], list[str]] | None = None, allow_delete: bool = True, **server_kw) -> Server:
    mcp = Server(name, instructions=INSTRUCTIONS, **server_kw)

    def resolve(ctx, ref: str) -> Project:
        store, acc = store_of(), account_of(ctx)
        if local_import:
            local_import()
        p = Project(store, project_prefix(acc, ref)) if "/" not in ref else None
        if p is not None and p.exists():
            return p
        cands = list_projects(store, acc)
        if ref in ("", "dernier", "latest", "last") and cands:
            return cands[0]
        for c in cands:
            obj = (c.manifest.get("object") or {}).get("name")
            if c.id.startswith(ref) or (obj and slug(obj) == slug(ref)):
                return c
        raise ValueError(f"projet introuvable : {ref!r}. Appeler list_projects.")

    async def run(fn, *a, **k):
        return await anyio.to_thread.run_sync(lambda: fn(*a, **k))

    @mcp.tool(name="list_projects")
    async def list_projects_tool(ctx: Context) -> str:
        """Liste les projets de capture de l'utilisateur, du plus récent au plus ancien."""
        def go():
            if local_import:
                local_import()
            return [p.summary() for p in list_projects(store_of(), account_of(ctx))]
        res = await run(go)
        return json.dumps({"projects": res} if res else {"projects": [], "hint": "Aucun projet. Prendre les photos avec l'appli de capture (envoi automatique) ou importer le zip exporté."}, ensure_ascii=False, indent=1)

    @mcp.tool()
    async def get_project(project_id: str, ctx: Context) -> str:
        """Détail d'un projet : objet, mire, éclairage, photos (vue, angles du téléphone, résolution) et état de l'analyse.
        project_id accepte l'identifiant (ou son début), le nom de l'objet, ou « dernier »."""
        def go():
            p = resolve(ctx, project_id)
            m = p.manifest
            photos = [{k: ph.get(k) for k in ("id", "view", "label", "width", "height", "object_pose", "captured_at")}
                      | {"tilt_deg": (ph.get("measured") or {}).get("tilt_deg"), "azimuth_rel_deg": (ph.get("measured") or {}).get("azimuth_rel_deg")}
                      for ph in m["photos"]]
            rig = {k: m["rig"].get(k) for k in ("board_set", "type", "world_frame", "box_inner_mm")}
            return {**p.summary(), "object_notes": (m.get("object") or {}).get("notes"), "rig": rig,
                    "lighting": m.get("lighting"), "photos": photos, "files": p.files()}
        return json.dumps(await run(go), ensure_ascii=False, indent=1)

    @mcp.tool()
    async def analyze_project(project_id: str, ctx: Context, force: bool = False) -> str:
        """Détecte les mires sur chaque photo, calibre l'objectif et calcule la pose (position et orientation) de chaque photo
        dans le repère de la boîte. À appeler avant toute mesure. Résultat mis en cache."""
        def go():
            a = A.analyze(resolve(ctx, project_id), force=force)
            photos = []
            for ph in a["photos"]:
                s = ph["pose"]
                photos.append({"photo_id": ph["photo_id"], "boards": ph["boards"], "corners": ph["corners"],
                               **({k: s[k] for k in ("camera_center_mm", "tilt_down_deg", "heading_deg", "reproj_error_px", "quality")}
                                  if s.get("ok") else {"pose": "échec", "reason": s.get("reason")})})
            c = a["calibration"]
            return {"summary": a["summary"], "calibration": {k: c.get(k) for k in ("method", "rms_px", "views", "hfov_deg", "note") if k in c},
                    "world_frame": a["world_frame"], "box_inner_mm": a["box_inner_mm"], "photos": photos,
                    "missing_photos": a["missing_photos"]}
        return json.dumps(await run(go), ensure_ascii=False, indent=1)

    @mcp.tool()
    async def view_photo(project_id: str, photo: str, ctx: Context, grid: bool = True, overlay: bool = False, max_px: int = 1600):
        """Affiche une photo. grid=True ajoute des graduations en pixels de l'image d'origine pour lire des coordonnées (u, v).
        overlay=True montre les coins de mire détectés et les axes X (rouge), Y (vert), Z (bleu) de la boîte.
        photo : identifiant (« 01_face »), vue (« face ») ou numéro (« 1 »)."""
        data, info = await run(A.photo_preview, resolve(ctx, project_id), photo, max_px, grid, overlay)
        return [_img(data, "jpeg"), json.dumps(info, ensure_ascii=False)]

    @mcp.tool()
    async def zoom_photo(project_id: str, photo: str, u: float, v: float, ctx: Context, half_size_px: int = 120, zoom: int = 4):
        """Agrandit la zone autour du pixel (u, v) avec un quadrillage tous les 10 px, pour pointer un coin ou une arête au pixel près."""
        data, info = await run(A.crop_zoom, resolve(ctx, project_id), photo, u, v, half_size_px, zoom)
        return [_img(data, "png"), json.dumps(info, ensure_ascii=False)]

    @mcp.tool()
    async def rectify_plane(project_id: str, photo: str, ctx: Context, plane: str = "z=0", px_per_mm: float = 3.0,
                            extent_mm: list[float] | None = None, grid: bool = True):
        """Vue redressée (orthogonale, à l'échelle) d'un plan de la boîte vu sur une photo : on y lit des cotes en mm.
        plane : « z=0 » (fond), « z=40 » (plan horizontal à 40 mm, ex. le dessus d'une pièce), « y=210 » (arrière), « x=0 » (côté).
        extent_mm : [min_a, max_a, min_b, max_b] pour cadrer (axes du plan, ex. [x0, x1, y0, y1] pour z=…).
        Seuls les points situés DANS ce plan sont à l'échelle. L'image sans quadrillage est enregistrée dans analysis/rectified/
        (calque d'esquisse Fusion 360 à l'échelle indiquée)."""
        data, info = await run(A.rectified_view, resolve(ctx, project_id), photo, plane, px_per_mm, extent_mm, grid)
        return [_img(data, "jpeg"), json.dumps(info, ensure_ascii=False)]

    @mcp.tool()
    async def measure_points(project_id: str, observations: list[dict], ctx: Context) -> str:
        """Calcule des points 3D (mm, repère boîte) et toutes les distances entre eux.
        observations : [{"label": "coin_av_g_haut", "photo": "01_face", "u": 812.5, "v": 640}, {"label": "coin_av_g_haut", "photo": "04_iso-ad", "u": 1033, "v": 702}, ...].
        Un même label vu sur 2 photos ou plus est triangulé (le plus fiable, vues écartées de plus de 20°).
        Un label vu sur une seule photo doit avoir "plane": "z=0" (ou z=…, y=…, x=…)."""
        return json.dumps(await run(A.measure_points, resolve(ctx, project_id), observations), ensure_ascii=False, indent=1)

    @mcp.tool()
    async def measure_on_plane(project_id: str, photo: str, plane: str, pixels: list[dict], ctx: Context) -> str:
        """Projette des pixels d'une photo sur un plan connu et donne les distances. Utile pour un contour posé sur le fond (plane « z=0 »)
        ou une face supérieure dont la hauteur est connue (plane « z=40 »). pixels : [{"label": "a", "u": 100, "v": 200}, ...]."""
        return json.dumps(await run(A.measure_on_plane, resolve(ctx, project_id), photo, plane, pixels), ensure_ascii=False, indent=1)

    @mcp.tool()
    async def check_overlay(project_id: str, photo: str, ctx: Context, segments: list[list[float]] | None = None,
                            boxes: list[list[float]] | None = None):
        """Contrôle visuel : dessine en rouge sur la photo des segments 3D [x1, y1, z1, x2, y2, z2] et/ou des pavés
        [x0, y0, z0, longueur_x, profondeur_y, hauteur_z] donnés en mm dans le repère de la boîte. Si les traits ne
        tombent pas sur les arêtes réelles, la mesure ou le modèle est faux."""
        segs = list(segments or [])
        for b in boxes or []:
            segs += A.box_edges(*b)
        data, info = await run(A.overlay_segments, resolve(ctx, project_id), photo, segs)
        return [_img(data, "jpeg"), json.dumps(info, ensure_ascii=False)]

    @mcp.tool()
    async def save_measurements(project_id: str, model: dict, ctx: Context) -> str:
        """Enregistre les cotes retenues et le plan de modélisation (dict libre : paramètres, esquisses, opérations) dans
        analysis/model.json, pour les retrouver plus tard ou régénérer le script Fusion 360."""
        def go():
            p = resolve(ctx, project_id)
            p.write("analysis/model.json", json.dumps(model, indent=2, ensure_ascii=False).encode(), "application/json")
            return {"saved": "analysis/model.json", "project_id": p.id}
        return json.dumps(await run(go), ensure_ascii=False)

    @mcp.tool()
    async def fusion_script(project_id: str, spec: dict, ctx: Context) -> str:
        """Génère un script Fusion 360 paramétrique (API Python) à partir d'une description simple et l'enregistre dans le projet.
        spec = {"name": "support", "parameters": {"bloc_l": 90, ...}, "features": [{"type": "box", "x": 0, "y": 0, "z": 0, "l": "bloc_l",
        "p": "bloc_p", "h": "bloc_h", "op": "new"}, {"type": "cylinder", "cx", "cy", "z", "d", "h", "op": "join"},
        {"type": "hole", "cx", "cy", "z", "d", "depth": "through" | mm}, {"type": "prism", "points": [[x, y], ...], "z", "h", "op"},
        {"type": "fillet" | "chamfer", "edges": "vertical" | "all", "r" | "d"}]}. Longueurs en mm, nombres ou noms de paramètres.
        Pour une forme hors de ces primitives, écrire le script à la main en suivant get_modeling_guide."""
        def go():
            from . import fusion
            code = fusion.generate(spec)
            p = resolve(ctx, project_id)
            n = slug(spec.get("name", "objet")).replace("-", "_")
            p.write(f"analysis/fusion/{n}.py", code.encode(), "text/x-python")
            p.write("analysis/model.json", json.dumps(spec, indent=2, ensure_ascii=False).encode(), "application/json")
            return (f"# Enregistré dans le projet : analysis/fusion/{n}.py\n"
                    f"# Fusion 360 : Utilitaires > Scripts et compléments > + > nouveau script « {n} », remplacer son contenu par ce code, Exécuter.\n\n" + code)
        return await run(go)

    @mcp.tool()
    async def get_modeling_guide() -> str:
        """Méthode de mesure et gabarit de script Fusion 360 (API Python, paramètres utilisateur) pour modéliser l'objet."""
        return GUIDE.read_text(encoding="utf-8")

    if allow_delete:
        @mcp.tool()
        async def delete_project(project_id: str, confirm: bool, ctx: Context) -> str:
            """Supprime définitivement un projet (photos et analyses). Demander confirmation à l'utilisateur et passer confirm=true."""
            if not confirm:
                return "Suppression non confirmée."
            def go():
                p = resolve(ctx, project_id)
                return p.store.delete_prefix(p.prefix)
            n = await run(go)
            return json.dumps({"deleted_files": n})

    @mcp.prompt()
    def modeliser_objet(projet: str = "dernier") -> str:
        """Modéliser dans Fusion 360 l'objet d'un projet de capture."""
        return (f"Modélise dans Fusion 360 l'objet du projet photo-to-cad « {projet} ». Suis la démarche de get_modeling_guide : "
                "analyse, mesures sur au moins deux vues, confirmation des cotes avec moi, puis script Fusion 360 paramétrique.")

    return mcp
