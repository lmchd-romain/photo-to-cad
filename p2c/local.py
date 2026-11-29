"""Serveur MCP local (stdio) : mode « confidentialité », sans cloud.

L'utilisateur exporte le zip depuis l'appli de capture (ou le reçoit par AirDrop, e-mail, clé USB…).
Le serveur importe automatiquement tout zip photo-to-cad trouvé dans les dossiers surveillés
(par défaut ~/Téléchargements, ~/Downloads, ~/Desktop, ~/Bureau, ~/Photo-to-CAD ; variable P2C_INBOX
pour en donner d'autres, séparés par « : » ou « ; »). Les projets importés sont rangés dans
~/.photo-to-cad/data (P2C_DATA_DIR) avec exactement la même arborescence que dans le cloud.

Claude Desktop, fichier claude_desktop_config.json :
    {"mcpServers": {"photo-to-cad": {"command": "p2c-mcp"}}}
Claude Code :
    claude mcp add photo-to-cad -- p2c-mcp
"""
from __future__ import annotations

import json
import os
import re
import zipfile
from pathlib import Path

from .mcp_tools import build_server
from .project import import_zip, sha256
from .storage import LocalStore

ACCOUNT = "local"


def inbox_dirs() -> list[Path]:
    env = os.environ.get("P2C_INBOX")
    if env:
        return [Path(p).expanduser() for p in re.split(r"[:;]", env) if p]
    home = Path.home()
    return [home / d for d in ("Downloads", "Téléchargements", "Desktop", "Bureau", "Photo-to-CAD")]


class Importer:
    def __init__(self, store: LocalStore):
        self.store = store
        self.index_key = "local-index.json"

    def _index(self) -> dict:
        raw = self.store.get(self.index_key)
        return json.loads(raw) if raw else {}

    def scan(self) -> list[str]:
        idx = self._index()
        imported = []
        for d in inbox_dirs():
            if not d.is_dir():
                continue
            for z in d.glob("*.zip"):
                key = f"{z}:{z.stat().st_size}:{int(z.stat().st_mtime)}"
                if key in idx:
                    continue
                try:
                    with zipfile.ZipFile(z) as zf:
                        names = zf.namelist()
                    if not any(n.endswith(("projet.json", "metadata.json")) for n in names):
                        idx[key] = None
                        continue
                    data = z.read_bytes()
                    p = import_zip(self.store, ACCOUNT, data)
                    idx[key] = {"project_id": p.id, "sha256": sha256(data)}
                    imported.append(p.id)
                except (zipfile.BadZipFile, ValueError, KeyError, OSError):
                    idx[key] = None
        self.store.put(self.index_key, json.dumps(idx).encode())
        return imported


def build(data_dir: str | None = None):
    store = LocalStore(data_dir or os.environ.get("P2C_DATA_DIR", "~/.photo-to-cad/data"))
    imp = Importer(store)
    mcp = build_server(lambda: store, lambda ctx: ACCOUNT, name="photo-to-cad (local)", local_import=imp.scan)

    @mcp.tool()
    async def import_project_zip(path: str) -> str:
        """Importe un zip exporté par l'appli de capture (chemin sur cet ordinateur). Les zips des dossiers surveillés
        (Téléchargements, Bureau, Photo-to-CAD) sont importés automatiquement."""
        p = import_zip(store, ACCOUNT, Path(path).expanduser().read_bytes())
        return json.dumps(p.summary(), ensure_ascii=False)

    @mcp.tool()
    async def export_file(project_id: str, file: str, destination: str) -> str:
        """Copie un fichier du projet (ex. analysis/fusion/support.py ou une vue redressée) vers un chemin de cet ordinateur."""
        from .project import Project, project_prefix

        p = Project(store, project_prefix(ACCOUNT, project_id))
        data = p.read(file)
        if data is None:
            raise FileNotFoundError(file)
        dest = Path(destination).expanduser()
        if dest.is_dir():
            dest = dest / Path(file).name
        dest.write_bytes(data)
        return str(dest)

    return mcp


def main():
    build().run()


if __name__ == "__main__":
    main()
