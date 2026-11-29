#!/usr/bin/env python3
"""Assemble brand/charte/charte.html à partir de charte.src.html en y insérant les SVG.

Usage : python brand/tools/build_charte.py   (après build_brand.py)
Marqueurs du gabarit : {{svg:chemin/relatif/a/brand.svg}}, {{sprite}}, {{icons}}.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
src = (ROOT / "charte" / "charte.src.html").read_text()


def inline(rel):
    s = (ROOT / rel).read_text()
    s = re.sub(r"<title>.*?</title>\n?", "", s)
    s = re.sub(r' width="[\d.]+" height="[\d.]+"', "", s, count=1)
    return s.strip()


src = re.sub(r"\{\{svg:([^}]+)\}\}", lambda m: inline(m.group(1)), src)
src = src.replace("{{sprite}}", (ROOT / "icons" / "sprite.svg").read_text().strip())
names = sorted(p.stem for p in (ROOT / "icons").glob("*.svg") if p.stem != "sprite")
src = src.replace("{{icons}}", "".join(
    f'<div><svg aria-hidden="true"><use href="#i-{n}"/></svg><span>{n}</span></div>' for n in names))
(ROOT / "charte" / "charte.html").write_text(src)
print("OK", ROOT / "charte" / "charte.html", len(src) // 1024, "Ko")
