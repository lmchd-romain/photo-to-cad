#!/usr/bin/env python3
"""Prépare l'appli de capture.

1. Recopie dans capture/app.html la description des jeux de mires (bloc RIG, généré depuis boards/boards.json),
   pour que chaque projet exporté embarque toute la géométrie nécessaire à l'analyse.
2. Construit capture/index.html (page autonome, servie par le serveur photo-to-cad sous /capture/ ou par
   n'importe quel hébergement HTTPS) à partir de capture/app.html, qui est aussi la source de l'artefact claude.ai.
"""
import json
import re
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent))
from p2c.boards import BOARD_SETS, build_rig  # noqa: E402

app = here / "app.html"
body = app.read_text(encoding="utf-8")
rigs = {k: build_rig(k) for k in BOARD_SETS}
block = "/* RIG:BEGIN */ const RIGS = " + json.dumps(rigs, ensure_ascii=False, separators=(",", ":")) + "; /* RIG:END */"
body, n = re.subn(r"/\* RIG:BEGIN \*/.*?/\* RIG:END \*/", lambda m: block, body, flags=re.S)
assert n == 1, "bloc RIG introuvable dans app.html"
app.write_text(body, encoding="utf-8")
head = ('<!doctype html>\n<html lang="fr"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
        '<style>*,*::before,*::after{box-sizing:border-box}body{margin:0}img{max-width:100%}'
        '[hidden]{display:none!important}</style></head><body>\n')
(here / "index.html").write_text(head + body + "\n</body></html>\n", encoding="utf-8")
print("capture/app.html (mires) et capture/index.html écrits")
