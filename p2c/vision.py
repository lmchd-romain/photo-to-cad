"""Vision : détection des mires, calibration, pose de chaque photo, triangulation et redressement.

Toutes les positions sont en mm dans le repère du monde du projet (voir ``p2c.boards``).
Convention caméra OpenCV : x_cam = R @ X_world + t ; l'image a son origine en haut à gauche.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import cv2
import numpy as np

from .boards import rig_boards

MIN_CORNERS_POSE = 6


# ---------------------------------------------------------------- détection
@dataclass
class Detection:
    photo_id: str
    size: tuple[int, int]  # (largeur, hauteur)
    per_board: dict[str, int] = field(default_factory=dict)  # mire -> nb de coins
    image_pts: np.ndarray = field(default_factory=lambda: np.zeros((0, 2)))
    world_pts: np.ndarray = field(default_factory=lambda: np.zeros((0, 3)))
    board_views: list = field(default_factory=list)  # [(board_id, obj_pts_board(N,3), img_pts(N,2))]
    marker_ids: list[int] = field(default_factory=list)

    @property
    def n(self) -> int:
        return len(self.image_pts)


def detect(photo_id: str, img: np.ndarray, rig: dict) -> Detection:
    gray = img if img.ndim == 2 else cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    h, w = gray.shape[:2]
    det = Detection(photo_id, (w, h))
    ip, wp = [], []
    for rb in rig_boards(rig):
        ch_corners, ch_ids, m_corners, m_ids = rb.detector.detectBoard(gray)
        if m_ids is not None:
            det.marker_ids += [int(i) for i in m_ids.ravel()]
        if ch_ids is None or len(ch_ids) < 4:
            continue
        ids = ch_ids.ravel()
        obj = rb.corners_board[ids]
        img_pts = ch_corners.reshape(-1, 2).astype(float)
        det.per_board[rb.id] = int(len(ids))
        det.board_views.append((rb.id, obj, img_pts))
        ip.append(img_pts)
        wp.append(rb.to_world(obj))
    if ip:
        det.image_pts = np.vstack(ip)
        det.world_pts = np.vstack(wp)
    det.marker_ids = sorted(set(det.marker_ids))
    return det


# ---------------------------------------------------------------- calibration
def default_intrinsics(size: tuple[int, int], hfov_deg: float = 66.0) -> tuple[np.ndarray, np.ndarray]:
    """Intrinsèques par défaut d'un objectif principal de téléphone (≈ 26 mm équivalent)."""
    w, h = size
    f = (max(w, h) / 2) / math.tan(math.radians(hfov_deg) / 2)
    K = np.array([[f, 0, w / 2], [0, f, h / 2], [0, 0, 1]], float)
    return K, np.zeros(5)


def calibrate(dets: list[Detection]) -> dict:
    """Calibration à partir des photos du projet (points 3D non coplanaires de la boîte).

    Modèle volontairement simple (focale unique, point principal, k1, k2) : quelques photos suffisent.
    Retombe sur les intrinsèques par défaut s'il n'y a pas assez de vues exploitables.
    """
    usable = [d for d in dets if d.n >= MIN_CORNERS_POSE]
    if not usable:
        return {"method": "none", "error": "aucune photo avec assez de coins détectés"}
    size = usable[0].size
    same = [d for d in usable if d.size == size]
    K0, D0 = default_intrinsics(size)
    if len(same) < 3:
        return {"method": "default", "image_size": list(size), "K": K0.tolist(), "dist": D0.tolist(),
                "rms_px": None, "views": len(same), "note": "moins de 3 photos exploitables : focale par défaut"}
    flags = (cv2.CALIB_USE_INTRINSIC_GUESS | cv2.CALIB_FIX_ASPECT_RATIO | cv2.CALIB_ZERO_TANGENT_DIST
             | cv2.CALIB_FIX_K3)
    # Les vues non coplanaires (2-3 faces) exigent l'estimation initiale ; on part de la focale par défaut.
    obj = [d.world_pts.astype(np.float32) for d in same]
    img = [d.image_pts.astype(np.float32) for d in same]
    # Une vue qui ne voit qu'une face est plane : OpenCV l'accepte aussi avec USE_INTRINSIC_GUESS.
    try:
        rms, K, D, _, _ = cv2.calibrateCamera(obj, img, size, K0.copy(), D0.copy(), flags=flags)
    except cv2.error as e:  # pragma: no cover - dépend des données
        return {"method": "default", "image_size": list(size), "K": K0.tolist(), "dist": D0.tolist(),
                "rms_px": None, "views": len(same), "note": f"échec de la calibration : {e}"}
    f = K[0, 0]
    if not (0.4 * max(size) < f < 3 * max(size)):
        return {"method": "default", "image_size": list(size), "K": K0.tolist(), "dist": D0.tolist(),
                "rms_px": float(rms), "views": len(same), "note": "focale estimée aberrante, valeur par défaut"}
    return {"method": "project-photos", "image_size": list(size), "K": K.tolist(), "dist": D.ravel().tolist(),
            "rms_px": float(rms), "views": len(same),
            "hfov_deg": float(2 * math.degrees(math.atan(size[0] / 2 / f)))}


def scaled_intrinsics(calib: dict, size: tuple[int, int]) -> tuple[np.ndarray, np.ndarray]:
    K = np.array(calib["K"], float).copy()
    D = np.array(calib["dist"], float)
    cw, ch = calib["image_size"]
    if (cw, ch) != tuple(size):
        if abs(cw / ch - size[0] / size[1]) > 0.01 and abs(cw / ch - size[1] / size[0]) < 0.01:
            # photo tournée de 90° par rapport à la calibration : on échange les axes
            K = np.array([[K[1, 1], 0, K[1, 2]], [0, K[0, 0], K[0, 2]], [0, 0, 1]])
            cw, ch = ch, cw
        sx, sy = size[0] / cw, size[1] / ch
        K[0] *= sx
        K[1] *= sy
    return K, D


# ---------------------------------------------------------------- pose
@dataclass
class Pose:
    photo_id: str
    R: np.ndarray
    t: np.ndarray
    K: np.ndarray
    D: np.ndarray
    size: tuple[int, int]
    reproj_px: float
    n: int
    boards: dict

    @property
    def center(self) -> np.ndarray:
        return (-self.R.T @ self.t).ravel()

    @property
    def view_dir(self) -> np.ndarray:
        return self.R[2]

    def P(self) -> np.ndarray:
        return self.K @ np.hstack([self.R, self.t.reshape(3, 1)])

    def project(self, X: np.ndarray) -> np.ndarray:
        rvec, _ = cv2.Rodrigues(self.R)
        p, _ = cv2.projectPoints(np.asarray(X, float).reshape(-1, 3), rvec, self.t, self.K, self.D)
        return p.reshape(-1, 2)

    def undistort_pts(self, uv: np.ndarray) -> np.ndarray:
        """Pixels -> coordonnées normalisées (sans distorsion)."""
        return cv2.undistortPoints(np.asarray(uv, float).reshape(-1, 1, 2), self.K, self.D).reshape(-1, 2)

    def ray(self, uv) -> tuple[np.ndarray, np.ndarray]:
        n = self.undistort_pts(np.array(uv, float).reshape(1, 2))[0]
        d = self.R.T @ np.array([n[0], n[1], 1.0])
        return self.center, d / np.linalg.norm(d)

    def summary(self) -> dict:
        c = self.center
        v = self.view_dir
        elev = math.degrees(math.asin(-v[2]))  # angle sous l'horizontale
        az = math.degrees(math.atan2(v[0], v[1]))  # 0 = vise vers +Y (vers l'arrière)
        return {"photo_id": self.photo_id, "ok": True, "camera_center_mm": [round(float(x), 1) for x in c],
                "view_dir": [round(float(x), 4) for x in v], "tilt_down_deg": round(elev, 1),
                "heading_deg": round(az, 1), "reproj_error_px": round(self.reproj_px, 2), "corners": self.n,
                "boards": self.boards, "R": self.R.tolist(), "t_mm": self.t.ravel().tolist()}


def solve_pose(det: Detection, K: np.ndarray, D: np.ndarray) -> Pose | None:
    if det.n < MIN_CORNERS_POSE:
        return None
    obj = det.world_pts.astype(np.float64)
    img = det.image_pts.astype(np.float64)
    ok, rvec, tvec = False, None, None
    # Initialisation robuste : si une seule mire est vue, IPPE (plan) ; sinon EPnP + RANSAC.
    if len(det.board_views) == 1:
        ok, rvec, tvec = cv2.solvePnP(obj, img, K, D, flags=cv2.SOLVEPNP_IPPE)
    else:
        ok, rvec, tvec, inl = cv2.solvePnPRansac(obj, img, K, D, reprojectionError=4.0, iterationsCount=200,
                                                 flags=cv2.SOLVEPNP_EPNP)
        if not ok:
            ok, rvec, tvec = cv2.solvePnP(obj, img, K, D, flags=cv2.SOLVEPNP_ITERATIVE)
    if not ok:
        return None
    rvec, tvec = cv2.solvePnPRefineLM(obj, img, K, D, rvec, tvec)
    proj, _ = cv2.projectPoints(obj, rvec, tvec, K, D)
    err = float(np.sqrt(np.mean(np.sum((proj.reshape(-1, 2) - img) ** 2, axis=1))))
    R, _ = cv2.Rodrigues(rvec)
    return Pose(det.photo_id, R, tvec.ravel(), K, D, det.size, err, det.n, dict(det.per_board))


# ---------------------------------------------------------------- mesures
def triangulate(obs: list[tuple[Pose, tuple[float, float]]]) -> dict:
    """Point 3D le plus proche de tous les rayons (moindres carrés), avec résidus."""
    A = np.zeros((3, 3))
    b = np.zeros(3)
    rays = []
    for pose, uv in obs:
        c, d = pose.ray(uv)
        M = np.eye(3) - np.outer(d, d)
        A += M
        b += M @ c
        rays.append((c, d))
    X = np.linalg.solve(A, b)
    dist = [float(np.linalg.norm((np.eye(3) - np.outer(d, d)) @ (X - c))) for c, d in rays]
    reproj = [float(np.linalg.norm(p.project(X)[0] - np.array(uv))) for p, uv in obs]
    angles = []
    for i in range(len(rays)):
        for j in range(i + 1, len(rays)):
            angles.append(math.degrees(math.acos(min(1, abs(float(rays[i][1] @ rays[j][1]))))))
    return {"xyz_mm": X, "ray_dist_mm": dist, "reproj_px": reproj, "max_ray_angle_deg": max(angles) if angles else 0}


def intersect_plane(pose: Pose, uv, plane: tuple[str, float]) -> np.ndarray | None:
    axis, value = plane
    k = "xyz".index(axis)
    c, d = pose.ray(uv)
    if abs(d[k]) < 1e-9:
        return None
    s = (value - c[k]) / d[k]
    if s <= 0:
        return None
    return c + s * d


def parse_plane(spec: str) -> tuple[str, float]:
    """« z=0 », « fond », « arriere », « cote », « z=42.5 »…"""
    named = {"fond": ("z", 0.0), "arriere": ("y", 210.0), "cote": ("x", 0.0)}
    s = spec.strip().lower().replace(" ", "")
    if s in named:
        return named[s]
    if len(s) >= 3 and s[0] in "xyz" and s[1] == "=":
        return s[0], float(s[2:])
    raise ValueError("plan attendu : 'z=<mm>', 'y=<mm>', 'x=<mm>', 'fond', 'arriere' ou 'cote'")


def _plane_axes(axis: str):
    # (axe horizontal de l'image redressée, axe vertical vers le haut de l'image)
    return {"z": ("x", "y"), "y": ("x", "z"), "x": ("y", "z")}[axis]


def rectify(img: np.ndarray, pose: Pose, plane: tuple[str, float], extent: tuple[float, float, float, float],
            px_per_mm: float = 3.0) -> tuple[np.ndarray, dict]:
    """Image redressée (vue orthogonale) d'un plan du monde.

    ``extent`` = (min_a, max_a, min_b, max_b) en mm selon les deux axes du plan. Le pixel (i, j) de la
    sortie correspond à a = min_a + (i + 0.5) / px_per_mm, b = max_b - (j + 0.5) / px_per_mm.
    """
    axis, value = plane
    ax_a, ax_b = _plane_axes(axis)
    a0, a1, b0, b1 = extent
    W = max(2, int(round((a1 - a0) * px_per_mm)))
    H = max(2, int(round((b1 - b0) * px_per_mm)))
    jj, ii = np.mgrid[0:H, 0:W].astype(np.float64)
    A = a0 + (ii + 0.5) / px_per_mm
    B = b1 - (jj + 0.5) / px_per_mm
    P = np.zeros((H * W, 3))
    P[:, "xyz".index(ax_a)] = A.ravel()
    P[:, "xyz".index(ax_b)] = B.ravel()
    P[:, "xyz".index(axis)] = value
    cam = (pose.R @ P.T).T + pose.t
    behind = cam[:, 2] <= 1
    uv = pose.project(P)
    uv[behind] = -1
    mx = uv[:, 0].reshape(H, W).astype(np.float32)
    my = uv[:, 1].reshape(H, W).astype(np.float32)
    out = cv2.remap(img, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(40, 40, 40))
    # obliquité : angle entre l'axe optique et la normale du plan
    n = np.zeros(3)
    n["xyz".index(axis)] = 1
    obliq = math.degrees(math.acos(min(1, abs(float(pose.view_dir @ n)))))
    info = {"plane": f"{axis}={value:g}", "axes": {"right": f"+{ax_a.upper()}", "up": f"+{ax_b.upper()}"},
            "extent_mm": {ax_a: [a0, a1], ax_b: [b0, b1]}, "px_per_mm": px_per_mm, "size_px": [W, H],
            "obliquity_deg": round(obliq, 1),
            "pixel_to_mm": f"{ax_a} = {a0:g} + (i + 0.5) / {px_per_mm:g} ; {ax_b} = {b1:g} - (j + 0.5) / {px_per_mm:g}"}
    return out, info


def draw_mm_grid(img: np.ndarray, info: dict, step_mm: float = 10.0) -> np.ndarray:
    """Quadrillage en mm sur une image redressée (traits fins tous les 10 mm, épais tous les 50 mm)."""
    out = img.copy()
    (ka, (a0, a1)), (kb, (b0, b1)) = list(info["extent_mm"].items())
    s = info["px_per_mm"]
    H, W = out.shape[:2]
    for k in range(int(math.ceil(a0 / step_mm)), int(a1 // step_mm) + 1):
        v = k * step_mm
        x = int(round((v - a0) * s))
        major = abs(v % 50) < 1e-6
        cv2.line(out, (x, 0), (x, H - 1), (0, 200, 255) if major else (0, 140, 200), 2 if major else 1)
        if major:
            cv2.putText(out, f"{ka}{v:g}", (x + 3, 14), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 220, 255), 1, cv2.LINE_AA)
    for k in range(int(math.ceil(b0 / step_mm)), int(b1 // step_mm) + 1):
        v = k * step_mm
        y = int(round((b1 - v) * s))
        major = abs(v % 50) < 1e-6
        cv2.line(out, (0, y), (W - 1, y), (0, 200, 255) if major else (0, 140, 200), 2 if major else 1)
        if major:
            cv2.putText(out, f"{kb}{v:g}", (3, y - 3), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 220, 255), 1, cv2.LINE_AA)
    return out


def draw_pixel_grid(img: np.ndarray, step: int | None = None) -> tuple[np.ndarray, int]:
    """Graduations en pixels de l'image d'origine pour lire des coordonnées (u, v)."""
    out = img.copy()
    H, W = out.shape[:2]
    step = step or (100 if max(W, H) <= 2400 else 200)
    fs = max(0.4, max(W, H) / 3000)
    th = max(1, int(round(max(W, H) / 1500)))
    for x in range(0, W, step):
        cv2.line(out, (x, 0), (x, H - 1), (255, 0, 255), th if x % (step * 5) else th + 1)
        cv2.putText(out, str(x), (x + 3, int(18 * fs * 2)), cv2.FONT_HERSHEY_SIMPLEX, fs, (255, 0, 255), th, cv2.LINE_AA)
    for y in range(0, H, step):
        cv2.line(out, (0, y), (W - 1, y), (255, 0, 255), th if y % (step * 5) else th + 1)
        cv2.putText(out, str(y), (3, y - 4), cv2.FONT_HERSHEY_SIMPLEX, fs, (255, 0, 255), th, cv2.LINE_AA)
    return out, step


def draw_detection(img: np.ndarray, det: Detection, pose: Pose | None = None) -> np.ndarray:
    out = img.copy()
    for p in det.image_pts:
        cv2.circle(out, (int(round(p[0])), int(round(p[1]))), 4, (0, 255, 0), -1)
    if pose is not None:
        # axes du monde : X rouge, Y vert, Z bleu, 100 mm
        o = pose.project(np.array([[0, 0, 0], [100, 0, 0], [0, 100, 0], [0, 0, 100]], float)).astype(int)
        for i, col in [(1, (0, 0, 255)), (2, (0, 255, 0)), (3, (255, 0, 0))]:
            cv2.line(out, tuple(o[0]), tuple(o[i]), col, 4, cv2.LINE_AA)
    return out
