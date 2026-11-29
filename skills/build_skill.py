#!/usr/bin/env python3
"""Recopie p2c/modeling_guide.md dans skills/fusion360-from-photos/SKILL.md (sous l'en-tête du skill) et crée le zip à importer dans claude.ai."""
import zipfile
from pathlib import Path

root = Path(__file__).resolve().parent.parent
skill = root / "skills" / "fusion360-from-photos" / "SKILL.md"
text = skill.read_text(encoding="utf-8")
marker = "-->\n\n"
head = text[: text.index(marker) + len(marker)]
skill.write_text(head + (root / "p2c" / "modeling_guide.md").read_text(encoding="utf-8"), encoding="utf-8")
out = root / "skills" / "fusion360-from-photos.zip"
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    z.write(skill, "fusion360-from-photos/SKILL.md")
print("SKILL.md à jour,", out.name, "créé")
