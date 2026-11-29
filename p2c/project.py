"""Format de projet de capture ``photo-to-cad/project@2`` : lecture, mise à niveau, import et export zip.

Arborescence d'un projet (identique dans le zip exporté par l'appli, en local et dans le cloud) :

    projet.json          manifeste (voir format/project.schema.json et docs/format-projet.md)
    photos/NN_<vue>.jpg  photos, dans l'ordre de la séquence guidée
    videos/video_NN.mp4  vidéos éventuelles
    analysis/            résultats calculés (détections, calibration, poses, vues redressées) - optionnel
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import unicodedata
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import PurePosixPath

from . import PROJECT_SCHEMA
from .boards import BOARD_SETS, build_rig
from .storage import Store

MANIFEST = "projet.json"
ALLOWED_DIRS = ("photos/", "videos/", "analysis/")
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".heic", ".webp"}
VIDEO_EXT = {".mp4", ".mov", ".webm"}


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def slug(s: str | None) -> str:
    s = unicodedata.normalize("NFD", s or "objet").encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return s or "objet"


def is_allowed_path(path: str) -> bool:
    p = PurePosixPath(path)
    if path == MANIFEST:
        return True
    if p.is_absolute() or ".." in p.parts or len(p.parts) != 2:
        return False
    return path.startswith(ALLOWED_DIRS) and bool(re.fullmatch(r"[A-Za-z0-9._-]{1,80}", p.name))


# ---------------------------------------------------------------- mise à niveau
def upgrade(manifest: dict) -> dict:
    """Ramène un manifeste au schéma courant (accepte ``photo-to-cad/capture@1`` de la première appli)."""
    schema = manifest.get("schema")
    if schema == PROJECT_SCHEMA:
        return manifest
    if schema != "photo-to-cad/capture@1":
        raise ValueError(f"schéma inconnu : {schema!r}")
    board = manifest.get("board") or "box-a4-30mm"
    photos = []
    for p in manifest.get("photos", []):
        q = dict(p)
        q["id"] = PurePosixPath(q["file"]).stem
        q["object_pose"] = "flipped" if q.pop("flipped", False) else "upright"
        photos.append(q)
    return {
        "schema": PROJECT_SCHEMA,
        "project_id": str(uuid.uuid4()),
        "object": {"name": manifest.get("object"), "notes": None},
        "created_at": manifest.get("created_at") or now_iso(),
        "updated_at": now_iso(),
        "status": "complete",
        "app": {"name": "mire-capture", "version": "1", "user_agent": (manifest.get("device") or {}).get("userAgent")},
        "rig": build_rig(board if board in BOARD_SETS else "box-a4-30mm"),
        "lighting": {"mode": "unknown", "notes": None},
        "camera": {"device_label": None, "intrinsics": None},
        "conventions": manifest.get("conventions", {}),
        "sequence": manifest.get("sequence", []),
        "photos": photos,
        "videos": manifest.get("videos", []),
        "upgraded_from": schema,
    }


def validate(m: dict) -> list[str]:
    """Contrôles essentiels (le schéma JSON complet est dans format/project.schema.json)."""
    errs = []
    if m.get("schema") != PROJECT_SCHEMA:
        errs.append(f"schema doit valoir {PROJECT_SCHEMA}")
    for k in ("project_id", "created_at", "rig", "photos"):
        if k not in m:
            errs.append(f"champ manquant : {k}")
    if not re.fullmatch(r"[A-Za-z0-9-]{8,64}", str(m.get("project_id", ""))):
        errs.append("project_id invalide")
    ids = set()
    for i, p in enumerate(m.get("photos", [])):
        if not is_allowed_path(p.get("file", "")) or not p["file"].startswith("photos/"):
            errs.append(f"photos[{i}].file invalide : {p.get('file')!r}")
        if p.get("id") in ids:
            errs.append(f"photos[{i}].id en double : {p.get('id')}")
        ids.add(p.get("id"))
    rig = m.get("rig") or {}
    if rig.get("type") not in ("box-3-faces", "sheet", "none"):
        errs.append("rig.type invalide")
    return errs


# ---------------------------------------------------------------- accès à un projet stocké
class Project:
    def __init__(self, store: Store, prefix: str):
        self.store = store
        self.prefix = prefix.rstrip("/") + "/"
        self._manifest = None

    @property
    def id(self) -> str:
        return self.prefix.rstrip("/").rsplit("/", 1)[-1]

    def read(self, path: str) -> bytes | None:
        return self.store.get(self.prefix + path)

    def write(self, path: str, data: bytes, content_type: str | None = None) -> None:
        self.store.put(self.prefix + path, data, content_type)
        if path == MANIFEST:
            self._manifest = None

    def exists(self) -> bool:
        return self.read(MANIFEST) is not None

    @property
    def manifest(self) -> dict:
        if self._manifest is None:
            raw = self.read(MANIFEST)
            if raw is None:
                raise FileNotFoundError(f"projet introuvable : {self.id}")
            self._manifest = upgrade(json.loads(raw))
        return self._manifest

    def files(self) -> list[str]:
        return [k[len(self.prefix):] for k in self.store.list(self.prefix)]

    def photo(self, ref: str) -> dict:
        """Photo par identifiant (« 01_face »), vue (« face »), nom de fichier ou numéro (« 1 »)."""
        photos = self.manifest["photos"]
        for p in photos:
            if ref in (p.get("id"), p.get("file"), p.get("view"), PurePosixPath(p.get("file", "")).name):
                return p
        if ref.isdigit() and 1 <= int(ref) <= len(photos):
            return photos[int(ref) - 1]
        raise KeyError(f"photo inconnue : {ref!r} (disponibles : {', '.join(p['id'] for p in photos)})")

    def summary(self) -> dict:
        m = self.manifest
        present = set(self.files())
        return {
            "project_id": m["project_id"], "object": (m.get("object") or {}).get("name"),
            "created_at": m.get("created_at"), "updated_at": m.get("updated_at"), "status": m.get("status"),
            "rig": m["rig"].get("board_set"), "rig_label": m["rig"].get("label") or m["rig"].get("board_set"), "lighting": (m.get("lighting") or {}).get("mode"),
            "photos": len(m["photos"]), "photos_received": sum(1 for p in m["photos"] if p["file"] in present),
            "videos": len(m.get("videos", [])), "analyzed": "analysis/analysis.json" in present,
        }

    def export_zip(self, include_analysis: bool = True) -> tuple[str, bytes]:
        m = self.manifest
        base = f"{slug((m.get('object') or {}).get('name'))}_{str(m.get('created_at', ''))[:10]}"
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
            z.writestr(f"{base}/{MANIFEST}", json.dumps(m, indent=2, ensure_ascii=False))
            for f in self.files():
                if f == MANIFEST or (not include_analysis and f.startswith("analysis/")):
                    continue
                z.writestr(f"{base}/{f}", self.read(f))
        return base + ".zip", buf.getvalue()


def project_prefix(account: str, project_id: str) -> str:
    return f"accounts/{account}/projects/{project_id}/"


def list_projects(store: Store, account: str) -> list[Project]:
    root = f"accounts/{account}/projects/"
    ids = sorted({k[len(root):].split("/", 1)[0] for k in store.list(root) if k.endswith("/" + MANIFEST)})
    projects = [Project(store, root + i) for i in ids]
    projects.sort(key=lambda p: p.manifest.get("updated_at") or "", reverse=True)
    return projects


def import_zip(store: Store, account: str, data: bytes) -> Project:
    """Importe un zip exporté par l'appli (projet@2 ou ancien capture@1)."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = [n for n in z.namelist() if not n.endswith("/") and "__MACOSX" not in n]
        man_name = next((n for n in names if PurePosixPath(n).name == MANIFEST), None) \
            or next((n for n in names if PurePosixPath(n).name == "metadata.json"), None)
        if man_name is None:
            raise ValueError("ni projet.json ni metadata.json dans le zip")
        root = str(PurePosixPath(man_name).parent)
        root = "" if root == "." else root + "/"
        manifest = upgrade(json.loads(z.read(man_name)))
        errs = validate(manifest)
        if errs:
            raise ValueError("projet invalide : " + " ; ".join(errs))
        proj = Project(store, project_prefix(account, manifest["project_id"]))
        for n in names:
            if not n.startswith(root) or n == man_name:
                continue
            rel = n[len(root):]
            if is_allowed_path(rel):
                proj.write(rel, z.read(n))
        manifest.setdefault("imported_at", now_iso())
        proj.write(MANIFEST, json.dumps(manifest, indent=2, ensure_ascii=False).encode())
        return proj


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def new_manifest(object_name: str | None, board_set: str = "box-a4-30mm", lighting: str = "ambient",
                 project_id: str | None = None, app_version: str = "2.0.0") -> dict:
    """Manifeste vide, identique à celui que crée l'appli de capture au début d'une séance."""
    t = now_iso()
    return {
        "schema": PROJECT_SCHEMA, "project_id": project_id or str(uuid.uuid4()),
        "object": {"name": object_name, "notes": None}, "created_at": t, "updated_at": t, "status": "capturing",
        "app": {"name": "mire-capture", "version": app_version, "user_agent": None},
        "rig": build_rig(board_set), "lighting": {"mode": lighting, "notes": None},
        "camera": {"device_label": None, "intrinsics": None},
        "conventions": {
            "tilt_deg": "angle de l'axe optique sous l'horizontale ; 0 = visée horizontale, 90 = visée verticale vers le bas",
            "roll_deg": "rotation autour de l'axe optique, 0 = téléphone droit",
            "azimuth_rel_deg": "rotation autour de l'objet vue de dessus, sens horaire, 0 = vue de face (boussole, indicatif)",
        },
        "sequence": [], "photos": [], "videos": [],
    }
