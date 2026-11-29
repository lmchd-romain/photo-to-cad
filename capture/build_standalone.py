#!/usr/bin/env python3
"""Construit capture/index.html (page autonome, pour GitHub Pages ou tout hébergement HTTPS)
à partir de capture/app.html, qui est la source publiée comme artefact claude.ai."""
from pathlib import Path

here = Path(__file__).resolve().parent
body = (here / "app.html").read_text(encoding="utf-8")
head = ('<!doctype html>\n<html lang="fr"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
        '<style>*,*::before,*::after{box-sizing:border-box}body{margin:0}img{max-width:100%}'
        '[hidden]{display:none!important}</style></head><body>\n')
(here / "index.html").write_text(head + body + "\n</body></html>\n", encoding="utf-8")
print("capture/index.html écrit")
