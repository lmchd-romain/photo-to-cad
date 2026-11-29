#!/usr/bin/env python3
"""Génère les fichiers imprimables du système visuel (SVG + PDF vectoriels) et kit_<taille>.json.

Usage : python visual/generate.py [S M L] [--serie 123456]
Sortie : visual/out/<taille>/{plateau_fixe,arriere,cote,anneau,disque_bleu,disque_vert}.{svg,pdf}, kit_<taille>.json
Dépendances : opencv-contrib-python, numpy, matplotlib (contours des textes), cairosvg (PDF)
"""
import json
import sys
from pathlib import Path

import dataclasses

import cairosvg

from vsys import SIZES, build

HERE = Path(__file__).resolve().parent


def main(names, serial=0):
    for n in names:
        sz = dataclasses.replace(SIZES[n], serial=serial)
        out = HERE / "out" / n
        out.mkdir(parents=True, exist_ok=True)
        sheets, kit = build(sz)
        for key, sh in sheets.items():
            svg = sh.svg()
            (out / f"{key}.svg").write_text(svg, encoding="utf-8")
            cairosvg.svg2pdf(bytestring=svg.encode("utf-8"), write_to=str(out / f"{key}.pdf"))
        (out / f"kit_{n}.json").write_text(json.dumps(kit, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
        print(n, "->", out, ", ".join(sheets))


if __name__ == "__main__":
    args = sys.argv[1:]
    serial = 0
    if "--serie" in args:
        i = args.index("--serie")
        serial = int(args[i + 1])
        del args[i:i + 2]
    main(args or list(SIZES), serial)
