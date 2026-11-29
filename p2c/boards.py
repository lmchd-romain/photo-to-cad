"""Description des mires (« rig ») et conversion des coins ChArUco vers le repère du monde.

Le repère du monde est celui de la boîte (mm) : origine au coin intérieur avant-gauche du fond,
X vers la droite, Y vers l'arrière, Z vers le haut. Pour une mire seule posée à plat, l'origine est
le coin avant-gauche de la mire, avec les mêmes axes.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

_REPO_BOARDS = Path(__file__).resolve().parent.parent / "boards" / "boards.json"
# Copie embarquée dans le paquet (installé sans le dépôt) ; tests/test_format.py vérifie qu'elle est à jour.
BOARDS_JSON = _REPO_BOARDS if _REPO_BOARDS.exists() else Path(__file__).resolve().parent / "boards.json"

# Jeux de mires proposés par l'appli de capture -> identifiants de boards.json
BOARD_SETS = {
    "box-a4-30mm": {"type": "box-3-faces", "boards": ["fond", "arriere", "cote"], "label": "Boîte 3 faces A4, cases 30 mm"},
    "sheet-a4-30mm": {"type": "sheet", "boards": ["fond"], "label": "Feuille A4 seule, cases 30 mm"},
    "sheet-a3-40mm": {"type": "sheet", "boards": ["sheet-a3-40mm"], "label": "Feuille A3, cases 40 mm"},
    "none": {"type": "none", "boards": [], "label": "Sans mire"},
}
# Une mire seule à plat : u -> X, v -> -Y, normale vers le bas ; origine au coin avant-gauche.
_FLAT_R = [[1, 0, 0], [0, -1, 0], [0, 0, -1]]


def load_boards_config(path: Path | None = None) -> dict:
    return json.loads(Path(path or BOARDS_JSON).read_text(encoding="utf-8"))


def build_rig(board_set: str, boards_cfg: dict | None = None) -> dict:
    """Construit le bloc ``rig`` d'un projet (autonome : contient toute la géométrie des mires)."""
    cfg = boards_cfg or load_boards_config()
    spec = BOARD_SETS.get(board_set)
    if spec is None:
        raise ValueError(f"jeu de mires inconnu : {board_set}")
    by_id = {b["id"]: b for b in cfg["boards"]}
    boards = []
    for bid in spec["boards"]:
        b = dict(by_id[bid])
        if spec["type"] == "sheet":
            h = b["squares_y"] * b["square_mm"]
            b["pose_in_world"] = {"R": _FLAT_R, "t_mm": [0.0, h, 0.0]}
        else:
            b["pose_in_world"] = b["pose_in_box"]
        b.pop("pose_in_box", None)
        b.pop("pdf", None)
        b["first_id"] = b["ids"][0]
        boards.append(b)
    rig = {
        "board_set": board_set,
        "label": spec["label"],
        "type": spec["type"],
        "dictionary": cfg["dictionary"],
        "legacy_pattern": cfg.get("legacy_pattern", False),
        "units": "mm",
        "world_frame": "origine coin intérieur avant-gauche du fond ; X droite, Y arrière, Z haut"
        if spec["type"] == "box-3-faces" else "origine coin avant-gauche de la mire ; X droite, Y arrière, Z haut",
        "boards": boards,
    }
    if spec["type"] == "box-3-faces":
        rig["box_inner_mm"] = cfg["box"]["inner_mm"]
    return rig


@dataclass
class RigBoard:
    id: str
    board: cv2.aruco.CharucoBoard
    detector: cv2.aruco.CharucoDetector
    R: np.ndarray
    t: np.ndarray
    corners_board: np.ndarray  # (N,3) coins dans le repère de la mire
    ids_range: tuple[int, int]

    def to_world(self, pts: np.ndarray) -> np.ndarray:
        return (self.R @ np.asarray(pts, float).T).T + self.t


def _key(rig: dict) -> str:
    return json.dumps(rig["boards"], sort_keys=True) + rig["dictionary"]


_cache: dict[str, list[RigBoard]] = {}


def rig_boards(rig: dict) -> list[RigBoard]:
    k = _key(rig)
    if k in _cache:
        return _cache[k]
    d = cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco, rig["dictionary"]))
    params = cv2.aruco.DetectorParameters()
    params.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    out = []
    for b in rig["boards"]:
        n = (b["squares_x"] * b["squares_y"]) // 2
        first = b.get("first_id", b["ids"][0])
        ids = np.arange(first, first + n, dtype=np.int32)
        board = cv2.aruco.CharucoBoard((b["squares_x"], b["squares_y"]), b["square_mm"], b["marker_mm"], d, ids)
        board.setLegacyPattern(bool(rig.get("legacy_pattern", False)))
        cp = cv2.aruco.CharucoParameters()
        cp.minMarkers = 1
        det = cv2.aruco.CharucoDetector(board, cp, params)
        pose = b["pose_in_world"]
        out.append(RigBoard(b["id"], board, det, np.array(pose["R"], float), np.array(pose["t_mm"], float),
                            np.asarray(board.getChessboardCorners(), float).reshape(-1, 3), (int(ids[0]), int(ids[-1]))))
    _cache[k] = out
    return out
