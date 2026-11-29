"""Test de l'appli de capture dans un vrai navigateur (Playwright) contre le serveur local :
activation du compte, envoi automatique, export zip au format projet@2, appairage du connecteur Claude."""
import base64
import hashlib
import io
import json
import os
import re
import secrets
import sys
import urllib.parse
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "demo"))

playwright = pytest.importorskip("playwright.sync_api")


@pytest.fixture(scope="module")
def photos(tmp_path_factory):
    import synth

    out = tmp_path_factory.mktemp("syn")
    # 3 vues suffisent pour ce test (rendu plus court)
    synth.main(str(out), views=synth.VIEWS[:3])
    return sorted((out / "photos").glob("*.jpg"))


def test_app_upload_zip_and_pairing(photos, tmp_path):
    from run_demo import http, start_server

    from p2c.analysis import analyze
    from p2c.project import import_zip
    from p2c.storage import LocalStore

    base, srv = start_server(str(tmp_path / "data"))
    try:
        with playwright.sync_playwright() as p:
            try:
                b = p.chromium.launch()
            except Exception:  # navigateur préinstallé d'une autre version de Playwright
                b = p.chromium.launch(executable_path=os.environ.get("CHROMIUM", "/opt/pw-browsers/chromium"))
            ctx = b.new_context(accept_downloads=True)
            jszip = os.environ.get("JSZIP_LOCAL", "/opt/node-tools/node_modules/jszip/dist/jszip.min.js")
            if Path(jszip).exists():  # bac à sable sans accès au CDN
                ctx.route("**/jszip.min.js", lambda r: r.fulfill(path=jszip, content_type="application/javascript"))
            ctx.route("https://fonts.googleapis.com/**", lambda r: r.abort())
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(base + "/capture/")
            page.click("#lotBtn")
            page.fill("#objName", "bloc test")
            page.select_option("#lighting", "box-led")
            page.click("#cloudOn")
            page.wait_for_function("localStorage.getItem('p2c-token')")
            page.click("#closeSheet")
            for f in photos:
                page.set_input_files("#nativePhoto", str(f))
                page.wait_for_timeout(300)
            page.wait_for_function(f"document.getElementById('cloudBadge').textContent.startsWith('☁ {len(photos)}/{len(photos)}')", timeout=20000)
            token = page.evaluate("localStorage.getItem('p2c-token')")
            dev = {"authorization": "Bearer " + token}
            st, lst, _ = http("GET", base + "/api/v1/projects", headers=dev)
            assert st == 200 and len(lst["projects"]) == 1, lst
            proj = lst["projects"][0]
            assert proj["photos_received"] == len(photos) and proj["object"] == "bloc test" and proj["lighting"] == "box-led"
            st, det, _ = http("GET", base + f"/api/v1/projects/{proj['project_id']}", headers=dev)
            assert det["manifest"]["schema"] == "photo-to-cad/project@2"
            assert all(ph["sha256"] for ph in det["manifest"]["photos"])

            # export zip depuis l'appli : même format, importable et analysable hors ligne
            page.click("#lotBtn")
            with page.expect_download() as dl:
                page.click("#exportZip")
            zdata = Path(dl.value.path()).read_bytes()
            names = zipfile.ZipFile(io.BytesIO(zdata)).namelist()
            assert any(n.endswith("/projet.json") for n in names) and sum("/photos/" in n and n.endswith(".jpg") for n in names) == len(photos)
            store = LocalStore(tmp_path / "local")
            pr = import_zip(store, "local", zdata)
            a = analyze(pr)
            assert a["summary"]["with_pose"] == len(photos), a["summary"]

            # appairage : page d'autorisation OAuth -> QR (#lier=CODE) ouvert dans l'appli -> Autoriser
            st, client, _ = http("POST", base + "/oauth/register", {"client_name": "Claude", "redirect_uris": ["https://claude.ai/api/mcp/auth_callback"]})
            ver = secrets.token_urlsafe(40)
            ch = base64.urlsafe_b64encode(hashlib.sha256(ver.encode()).digest()).rstrip(b"=").decode()
            q = urllib.parse.urlencode({"response_type": "code", "client_id": client["client_id"], "redirect_uri": client["redirect_uris"][0],
                                        "code_challenge": ch, "code_challenge_method": "S256", "state": "s1"})
            pc = ctx.new_page()
            pc.goto(base + "/oauth/authorize?" + q)
            code = re.search(r'const code = "([A-Z0-9]{8})"', pc.content()).group(1)
            page.goto(base + "/capture/#lier=" + code)
            page.wait_for_selector("#pairCard:not([hidden])")
            assert "Claude" in page.text_content("#pairText")
            page.click("#pairOk")
            pc.wait_for_url(re.compile(r"https://claude\.ai/api/mcp/auth_callback\?code=.*state=s1"), timeout=15000, wait_until="commit")
            assert not errors, errors
            b.close()
    finally:
        srv.should_exit = True
