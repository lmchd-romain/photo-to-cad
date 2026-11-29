"""Analyse d'un projet : détection des mires, calibration, poses, mesures et vues redressées.

Les résultats sont écrits dans ``analysis/analysis.json`` (schéma ``photo-to-cad/analysis@1``)
et réutilisés tant que les photos ne changent pas.
"""
from __future__ import annotations

import json
import math
from itertools import combinations

import cv2
import numpy as np

from . import ANALYSIS_SCHEMA
from . import vision as V
from .project import Project, now_iso, sha256

ANALYSIS = "analysis/analysis.json"


def load_image(project: Project, photo: dict) -> np.ndarray:
    raw = project.read(photo["file"])
    if raw is None:
        raise FileNotFoundError(f"photo pas encore reçue : {photo['file']}")
    img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)  # applique l'orientation EXIF
    if img is None:
        raise ValueError(f"format d'image non lu par OpenCV : {photo['file']} (HEIC ? exporter en JPEG)")
    return img


def _fingerprint(project: Project) -> str:
    m = project.manifest
    parts = [json.dumps(m["rig"], sort_keys=True)]
    for p in m["photos"]:
        raw = project.read(p["file"])
        parts.append(p["file"] + ":" + (sha256(raw) if raw is not None else "absent"))
    return sha256("|".join(parts).encode())


def analyze(project: Project, force: bool = False) -> dict:
    fp = _fingerprint(project)
    if not force:
        cached = project.read(ANALYSIS)
        if cached:
            a = json.loads(cached)
            if a.get("fingerprint") == fp:
                return a
    m = project.manifest
    rig = m["rig"]
    if rig.get("type") == "none":
        raise ValueError("projet sans mire : aucune mesure possible")
    dets, missing = [], []
    for p in m["photos"]:
        try:
            img = load_image(project, p)
        except FileNotFoundError:
            missing.append(p["id"])
            continue
        dets.append(V.detect(p["id"], img, rig))
    intr = (m.get("camera") or {}).get("intrinsics")
    calib = intr if intr and intr.get("K") else V.calibrate(dets)
    photos = []
    for d in dets:
        entry = {"photo_id": d.photo_id, "image_size": list(d.size), "corners": d.n, "boards": d.per_board,
                 "marker_ids": d.marker_ids}
        pose = None
        if calib.get("K") and d.n >= V.MIN_CORNERS_POSE:
            K, D = V.scaled_intrinsics(calib, d.size)
            pose = V.solve_pose(d, K, D)
        if pose is None:
            entry["pose"] = {"ok": False, "reason": f"{d.n} coins détectés (minimum {V.MIN_CORNERS_POSE})"}
        else:
            s = pose.summary()
            s["quality"] = "bonne" if s["reproj_error_px"] < 1.5 and len(d.per_board) >= 2 else \
                "moyenne" if s["reproj_error_px"] < 3 else "faible"
            entry["pose"] = s
        photos.append(entry)
    ok = [p for p in photos if p["pose"].get("ok")]
    result = {
        "schema": ANALYSIS_SCHEMA, "computed_at": now_iso(), "fingerprint": fp,
        "world_frame": rig.get("world_frame"), "box_inner_mm": rig.get("box_inner_mm"),
        "calibration": calib, "photos": photos, "missing_photos": missing,
        "summary": {"photos": len(m["photos"]), "with_pose": len(ok),
                    "median_reproj_px": float(np.median([p["pose"]["reproj_error_px"] for p in ok])) if ok else None},
    }
    project.write(ANALYSIS, json.dumps(result, indent=2).encode(), "application/json")
    return result


def _poses(project: Project) -> dict[str, V.Pose]:
    a = analyze(project)
    calib = a["calibration"]
    out = {}
    for p in a["photos"]:
        s = p["pose"]
        if not s.get("ok"):
            continue
        K, D = V.scaled_intrinsics(calib, tuple(p["image_size"]))
        out[p["photo_id"]] = V.Pose(p["photo_id"], np.array(s["R"]), np.array(s["t_mm"]), K, D,
                                    tuple(p["image_size"]), s["reproj_error_px"], s["corners"], s["boards"])
    return out


def pose_for(project: Project, photo_ref: str) -> tuple[dict, V.Pose]:
    photo = project.photo(photo_ref)
    poses = _poses(project)
    if photo["id"] not in poses:
        raise ValueError(f"pas de pose pour {photo['id']} : trop peu de coins de mire visibles")
    return photo, poses[photo["id"]]


def measure_points(project: Project, observations: list[dict]) -> dict:
    """Points 3D à partir de pixels cliqués.

    ``observations`` : [{"label": "coin_avant_gauche_haut", "photo": "01_face", "u": 812, "v": 640}, ...]
    Un point vu sur 2 photos ou plus est triangulé. Un point vu sur une seule photo doit porter
    ``"plane": "z=0"`` (ou y=…, x=…) : on intersecte alors le rayon avec ce plan.
    """
    poses = _poses(project)
    by_label: dict[str, list[dict]] = {}
    for o in observations:
        by_label.setdefault(o["label"], []).append(o)
    points, warnings = {}, []
    for label, obs in by_label.items():
        pairs = []
        for o in obs:
            ph = project.photo(str(o["photo"]))
            if ph["id"] not in poses:
                warnings.append(f"{label} : pas de pose pour {ph['id']}, observation ignorée")
                continue
            pairs.append((poses[ph["id"]], (float(o["u"]), float(o["v"]))))
        if len(pairs) >= 2:
            t = V.triangulate(pairs)
            q = "bonne" if max(t["reproj_px"]) < 4 and t["max_ray_angle_deg"] > 15 else "à vérifier"
            if t["max_ray_angle_deg"] < 10:
                warnings.append(f"{label} : angle entre les vues de {t['max_ray_angle_deg']:.0f}° seulement, profondeur imprécise")
            points[label] = {"xyz_mm": [round(float(x), 2) for x in t["xyz_mm"]], "method": f"triangulation {len(pairs)} vues",
                             "reproj_px": [round(x, 1) for x in t["reproj_px"]],
                             "ray_angle_deg": round(t["max_ray_angle_deg"], 1), "quality": q}
        elif len(pairs) == 1:
            plane = next((o.get("plane") for o in obs if o.get("plane")), None)
            if not plane:
                warnings.append(f"{label} : une seule vue ; ajouter une 2e vue ou préciser \"plane\" (ex. \"z=0\")")
                continue
            X = V.intersect_plane(pairs[0][0], pairs[0][1], V.parse_plane(plane))
            if X is None:
                warnings.append(f"{label} : le rayon ne coupe pas le plan {plane}")
                continue
            points[label] = {"xyz_mm": [round(float(x), 2) for x in X], "method": f"intersection avec {plane}", "quality": "selon le plan"}
    dists = {}
    labels = list(points)
    for a, b in combinations(labels, 2):
        pa, pb = np.array(points[a]["xyz_mm"]), np.array(points[b]["xyz_mm"])
        d = pb - pa
        dists[f"{a} -> {b}"] = {"distance_mm": round(float(np.linalg.norm(d)), 2),
                                "dx": round(float(d[0]), 2), "dy": round(float(d[1]), 2), "dz": round(float(d[2]), 2)}
    return {"frame": project.manifest["rig"].get("world_frame"), "points": points, "distances": dists, "warnings": warnings}


def plane_extent(project: Project, plane: tuple[str, float]) -> tuple[float, float, float, float]:
    rig = project.manifest["rig"]
    box = rig.get("box_inner_mm")
    if not box:
        b = rig["boards"][0]
        box = [b["squares_x"] * b["square_mm"], b["squares_y"] * b["square_mm"], 200]
    X, Y, Z = box
    return {"z": (0, X, 0, Y), "y": (0, X, 0, Z), "x": (0, Y, 0, Z)}[plane[0]]


def rectified_view(project: Project, photo_ref: str, plane_spec: str, px_per_mm: float = 3.0,
                   extent: list[float] | None = None, grid: bool = True) -> tuple[bytes, dict]:
    photo, pose = pose_for(project, photo_ref)
    plane = V.parse_plane(plane_spec)
    ext = tuple(extent) if extent else plane_extent(project, plane)
    img = load_image(project, photo)
    out, info = V.rectify(img, pose, plane, ext, px_per_mm)
    clean = cv2.imencode(".png", out)[1].tobytes()
    name = f"analysis/rectified/{photo['id']}_{info['plane'].replace('=', '')}_{px_per_mm:g}ppmm.png"
    project.write(name, clean, "image/png")
    info["file"] = name
    info["photo_id"] = photo["id"]
    if info["obliquity_deg"] > 35:
        info["warning"] = "vue très oblique sur ce plan : les cotes seront peu précises, préférer une vue plus en face"
    shown = V.draw_mm_grid(out, info) if grid else out
    return cv2.imencode(".jpg", shown, [cv2.IMWRITE_JPEG_QUALITY, 88])[1].tobytes(), info


def measure_on_plane(project: Project, photo_ref: str, plane_spec: str, pixels: list[dict]) -> dict:
    """Pixels d'une seule photo -> points d'un plan connu (ex. le fond z=0, ou le dessus d'un bloc z=40)."""
    _, pose = pose_for(project, photo_ref)
    plane = V.parse_plane(plane_spec)
    pts = {}
    for p in pixels:
        X = V.intersect_plane(pose, (float(p["u"]), float(p["v"])), plane)
        pts[p.get("label", f"p{len(pts) + 1}")] = None if X is None else [round(float(x), 2) for x in X]
    labels = [k for k, v in pts.items() if v]
    dists = {f"{a} -> {b}": round(float(np.linalg.norm(np.subtract(pts[b], pts[a]))), 2) for a, b in combinations(labels, 2)}
    return {"plane": plane_spec, "points": pts, "distances_mm": dists}


def photo_preview(project: Project, photo_ref: str, max_px: int = 1600, grid: bool = True, overlay: bool = False) -> tuple[bytes, dict]:
    photo = project.photo(photo_ref)
    img = load_image(project, photo)
    H, W = img.shape[:2]
    info = {"photo_id": photo["id"], "view": photo.get("view"), "original_size": [W, H]}
    if overlay:
        try:
            _, pose = pose_for(project, photo["id"])
            det = V.detect(photo["id"], img, project.manifest["rig"])
            img = V.draw_detection(img, det, pose)
        except Exception as e:  # noqa: BLE001
            info["overlay_error"] = str(e)
    if grid:
        img, step = V.draw_pixel_grid(img)
        info["grid_step_px"] = step
    scale = min(1.0, max_px / max(W, H))
    if scale < 1:
        img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    info["display_scale"] = round(scale, 4)
    info["note"] = ("Les graduations magenta sont en pixels de l'image ORIGINALE : donner u, v dans ce repère "
                    "(ne pas utiliser les pixels de l'aperçu réduit).")
    return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes(), info


def crop_zoom(project: Project, photo_ref: str, u: float, v: float, half: int = 120, zoom: int = 4) -> tuple[bytes, dict]:
    """Agrandissement autour d'un pixel, avec graduations fines, pour pointer un coin au pixel près."""
    photo = project.photo(photo_ref)
    img = load_image(project, photo)
    H, W = img.shape[:2]
    x0, y0 = int(max(0, u - half)), int(max(0, v - half))
    x1, y1 = int(min(W, u + half)), int(min(H, v + half))
    crop = cv2.resize(img[y0:y1, x0:x1], None, fx=zoom, fy=zoom, interpolation=cv2.INTER_NEAREST)
    step = 10
    for x in range((x0 // step + 1) * step, x1, step):
        X = (x - x0) * zoom
        major = x % 50 == 0
        cv2.line(crop, (X, 0), (X, crop.shape[0] - 1), (255, 0, 255), 2 if major else 1)
        if major:
            cv2.putText(crop, str(x), (X + 2, 14), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 0, 255), 1, cv2.LINE_AA)
    for y in range((y0 // step + 1) * step, y1, step):
        Y = (y - y0) * zoom
        major = y % 50 == 0
        cv2.line(crop, (0, Y), (crop.shape[1] - 1, Y), (255, 0, 255), 2 if major else 1)
        if major:
            cv2.putText(crop, str(y), (2, Y - 3), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 0, 255), 1, cv2.LINE_AA)
    return cv2.imencode(".png", crop)[1].tobytes(), {"photo_id": photo["id"], "window_px": [x0, y0, x1, y1], "zoom": zoom,
                                                     "grid": "traits tous les 10 px, étiquettes tous les 50 px (pixels de l'original)"}


def overlay_segments(project: Project, photo_ref: str, segments: list[list[float]], max_px: int = 1600) -> tuple[bytes, dict]:
    """Dessine des segments 3D (mm, repère boîte) sur une photo : contrôle visuel d'un modèle ou de mesures."""
    photo, pose = pose_for(project, photo_ref)
    img = load_image(project, photo)
    H, W = img.shape[:2]
    th = max(2, int(round(max(W, H) / 800)))
    for sgm in segments:
        a, b = pose.project(np.array([sgm[:3], sgm[3:6]], float))
        cv2.line(img, tuple(int(round(x)) for x in a), tuple(int(round(x)) for x in b), (0, 0, 255), th, cv2.LINE_AA)
    scale = min(1.0, max_px / max(W, H))
    if scale < 1:
        img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes(), {"photo_id": photo["id"], "segments": len(segments)}


def box_edges(x0, y0, z0, l, p, h) -> list[list[float]]:
    """12 arêtes d'un pavé (aide pour overlay_segments)."""
    c = [(x0 + i * l, y0 + j * p, z0 + k * h) for i in (0, 1) for j in (0, 1) for k in (0, 1)]
    out = []
    for a in range(8):
        for b in range(a + 1, 8):
            if sum(x != y for x, y in zip(c[a], c[b])) == 1:
                out.append([*c[a], *c[b]])
    return out


def angle_check(project: Project) -> list[dict]:
    """Compare les angles relevés par le téléphone à ceux calculés depuis la mire (contrôle de cohérence)."""
    a = analyze(project)
    m = {p["id"]: p for p in project.manifest["photos"]}
    out = []
    for p in a["photos"]:
        s = p["pose"]
        meas = (m.get(p["photo_id"]) or {}).get("measured") or {}
        if s.get("ok"):
            out.append({"photo_id": p["photo_id"], "tilt_phone_deg": meas.get("tilt_deg"), "tilt_board_deg": s["tilt_down_deg"],
                        "delta_deg": None if meas.get("tilt_deg") is None else round(s["tilt_down_deg"] - meas["tilt_deg"], 1)})
    return out


def distance(a, b) -> float:
    return math.dist(a, b)
