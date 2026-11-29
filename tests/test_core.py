import asyncio
import base64
import hashlib
import io
import json
import os
import secrets
import sys
import urllib.parse
import zipfile
from pathlib import Path

import numpy as np
import pytest

from p2c import fusion
from p2c.analysis import analyze, measure_points
from p2c.boards import build_rig
from p2c.project import Project, import_zip, new_manifest, project_prefix, upgrade, validate
from p2c.storage import LocalStore

ROOT = Path(__file__).resolve().parent.parent


def make_project(store, synthetic, account="local"):
    truth = json.loads((synthetic / "truth.json").read_text())
    man = new_manifest("bloc", lighting="box-led")
    p = Project(store, project_prefix(account, man["project_id"]))
    for vid, v in truth["views"].items():
        p.write(v["file"], (synthetic / v["file"]).read_bytes())
        man["photos"].append({"id": Path(v["file"]).stem, "file": v["file"], "view": vid, "label": vid})
    man["status"] = "complete"
    p.write("projet.json", json.dumps(man).encode())
    return p, truth


def test_embedded_copies_in_sync():
    assert json.loads((ROOT / "p2c/boards.json").read_text()) == json.loads((ROOT / "boards/boards.json").read_text())
    skill = (ROOT / "skills/fusion360-from-photos/SKILL.md").read_text(encoding="utf-8")
    assert skill.endswith((ROOT / "p2c/modeling_guide.md").read_text(encoding="utf-8"))
    app = (ROOT / "capture/app.html").read_text(encoding="utf-8")
    assert json.dumps(build_rig("box-a4-30mm"), ensure_ascii=False, separators=(",", ":")) in app, "lancer capture/build_standalone.py"


def test_manifest_schema():
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads((ROOT / "format/project.schema.json").read_text())
    m = new_manifest("x")
    m["photos"].append({"id": "01_face", "file": "photos/01_face.jpg", "view": "face", "object_pose": "upright"})
    jsonschema.validate(m, schema)
    assert validate(m) == []
    bad = dict(m, photos=[{"id": "a", "file": "../etc/passwd"}])
    assert validate(bad)


def test_upgrade_capture_v1():
    v1 = {"schema": "photo-to-cad/capture@1", "object": "support", "board": "box-a4-30mm",
          "photos": [{"file": "photos/01_face.jpg", "view": "face", "flipped": False}, {"file": "photos/06_dessous.jpg", "view": "dessous", "flipped": True}]}
    m = upgrade(v1)
    assert m["schema"] == "photo-to-cad/project@2" and m["object"]["name"] == "support"
    assert [p["object_pose"] for p in m["photos"]] == ["upright", "flipped"] and m["rig"]["type"] == "box-3-faces"
    assert validate(m) == []


def test_analysis_and_measures(synthetic, tmp_path):
    store = LocalStore(tmp_path)
    p, truth = make_project(store, synthetic)
    a = analyze(p)
    assert a["summary"]["with_pose"] == len(truth["views"])
    K = np.array(a["calibration"]["K"])
    assert abs(K[0, 0] - truth["K"][0][0]) / truth["K"][0][0] < 0.01
    for ph in a["photos"]:
        c = np.array(truth["views"][ph["photo_id"].split("_", 1)[1]]["center"])
        assert np.linalg.norm(np.array(ph["pose"]["camera_center_mm"]) - c) < 3
    # points pointés sans bruit : triangulation à moins de 0,5 mm
    obs = []
    for label in ("bloc_gav_h", "bloc_dav_h"):
        X = truth["points"][label]
        for vid in ("face", "iso-ad", "dessus"):
            v = truth["views"][vid]
            x = np.array(truth["K"]) @ (np.array(v["R"]) @ X + np.array(v["t"]))
            obs.append({"label": label, "photo": vid, "u": x[0] / x[2], "v": x[1] / x[2]})
    m = measure_points(p, obs)
    d = m["distances"]["bloc_gav_h -> bloc_dav_h"]["distance_mm"]
    assert abs(d - truth["object"]["block_size"][0]) < 0.5, m
    # le cache est réutilisé
    assert analyze(p)["computed_at"] == a["computed_at"]
    # export puis import : même projet, même résultat
    name, data = p.export_zip()
    p2 = import_zip(LocalStore(tmp_path / "other"), "local", data)
    assert p2.id == p.id and sorted(p2.files()) == sorted(p.files())


def test_fusion_script_runs_against_mock(tmp_path):
    from run_demo import mock_fusion

    spec = {"name": "pièce", "parameters": {"l": 50, "p": 30, "h": 10, "d": 6},
            "features": [{"type": "box", "l": "l", "p": "p", "h": "h"},
                         {"type": "hole", "cx": "l/2", "cy": "p/2", "z": "h", "d": "d", "depth": "through"},
                         {"type": "prism", "points": [[0, 0], [10, 0], [0, 10]], "z": "h", "h": 5, "op": "join"},
                         {"type": "fillet", "edges": "vertical", "r": 2}]}
    f = tmp_path / "s.py"
    f.write_text(fusion.generate(spec))
    msg, nparams, nextr = mock_fusion(f)
    assert nparams == 4 and nextr == 3 and msg.startswith("Modèle")
    with pytest.raises(ValueError):
        fusion.generate({"features": [{"type": "sphere"}]})


def _oauth(base, dev, http):
    st, client, _ = http("POST", base + "/oauth/register", {"client_name": "Claude", "redirect_uris": ["https://claude.ai/cb"]})
    ver = secrets.token_urlsafe(40)
    ch = base64.urlsafe_b64encode(hashlib.sha256(ver.encode()).digest()).rstrip(b"=").decode()
    q = urllib.parse.urlencode({"response_type": "code", "client_id": client["client_id"], "redirect_uri": "https://claude.ai/cb",
                                "code_challenge": ch, "code_challenge_method": "S256", "state": "s"})
    st, page, _ = http("GET", base + "/oauth/authorize?" + q)
    import re
    code = re.search(r'const code = "([A-Z0-9]{8})"', page.decode()).group(1)
    st, poll, _ = http("GET", f"{base}/oauth/authorize/poll/{code}")
    assert poll["status"] == "pending"
    assert http("POST", f"{base}/api/v1/pair/{code}/approve", headers=dev)[0] == 200
    assert http("POST", f"{base}/api/v1/pair/{code}/approve", headers=dev)[0] == 410  # usage unique
    st, poll, _ = http("GET", f"{base}/oauth/authorize/poll/{code}")
    ac = urllib.parse.parse_qs(urllib.parse.urlparse(poll["redirect"]).query)["code"][0]
    form = {"grant_type": "authorization_code", "code": ac, "client_id": client["client_id"], "redirect_uri": "https://claude.ai/cb"}
    assert http("POST", base + "/oauth/token", form=dict(form, code_verifier="mauvais"))[0] == 400
    # le code a été consommé par la tentative ratée : il faut recommencer (protection contre le rejeu)
    assert http("POST", base + "/oauth/token", form=dict(form, code_verifier=ver))[0] == 400
    return client, ver


def test_server_auth_flows(synthetic, tmp_path):
    from run_demo import http, start_server

    store = LocalStore(tmp_path / "data")
    base, srv = start_server(str(tmp_path / "data"))
    try:
        st, acc, _ = http("POST", base + "/api/v1/accounts", {})
        dev = {"authorization": "Bearer " + acc["token"]}
        assert http("GET", base + "/api/v1/me")[0] == 401
        st, me, _ = http("GET", base + "/api/v1/me", headers=dev)
        assert me["plan"] == "trial" and me["cloud_sync"]
        # chemins interdits
        assert http("PUT", f"{base}/api/v1/projects/abcdefgh12/files/analysis/x.json", b"{}", dev)[0] == 400
        assert http("PUT", f"{base}/api/v1/projects/abcdefgh12/files/photos/..%2Fx.jpg", b"x", dev)[0] in (400, 404)
        # manifeste dont l'identifiant ne correspond pas à l'URL
        m = new_manifest("x")
        assert http("PUT", f"{base}/api/v1/projects/abcdefgh12/files/projet.json", m, dev)[0] == 400
        client, _ = _oauth(base, dev, http)
        # crédits
        st, cr, _ = http("GET", base + "/api/v1/credits", headers=dev)
        assert cr["balance"] == 4 and cr["costs"]["full"] == 2
        # offre gratuite : envoi refusé (402)
        accounts = [k for k in store.list("auth/accounts/")]
        rec = json.loads(store.get(accounts[0]))
        rec["plan"], rec["trial_ends_at"] = "free", 0
        store.put(accounts[0], json.dumps(rec).encode())
        st, r, _ = http("PUT", f"{base}/api/v1/projects/{m['project_id']}/files/projet.json", m, dev)
        assert st == 402 and r["error"] == "plan_required"
        st, r, _ = http("POST", f"{base}/api/v1/projects/{m['project_id']}/generations", {"kind": "full"}, dev)
        assert st in (402, 404)
    finally:
        srv.should_exit = True


def test_connection_revocation_blocks_mcp(synthetic, tmp_path):
    from run_demo import http, start_server

    base, srv = start_server(str(tmp_path / "data"))
    try:
        st, acc, _ = http("POST", base + "/api/v1/accounts", {})
        dev = {"authorization": "Bearer " + acc["token"]}
        st, client, _ = http("POST", base + "/oauth/register", {"client_name": "Claude", "redirect_uris": ["https://claude.ai/cb"]})
        ver = secrets.token_urlsafe(40)
        ch = base64.urlsafe_b64encode(hashlib.sha256(ver.encode()).digest()).rstrip(b"=").decode()
        q = urllib.parse.urlencode({"response_type": "code", "client_id": client["client_id"], "redirect_uri": "https://claude.ai/cb",
                                    "code_challenge": ch, "code_challenge_method": "S256"})
        import re
        code = re.search(r'const code = "([A-Z0-9]{8})"', http("GET", base + "/oauth/authorize?" + q)[1].decode()).group(1)
        http("POST", f"{base}/api/v1/pair/{code}/approve", headers=dev)
        poll = http("GET", f"{base}/oauth/authorize/poll/{code}")[1]
        ac = urllib.parse.parse_qs(urllib.parse.urlparse(poll["redirect"]).query)["code"][0]
        st, tok, _ = http("POST", base + "/oauth/token", form={"grant_type": "authorization_code", "code": ac, "client_id": client["client_id"],
                                                                "redirect_uri": "https://claude.ai/cb", "code_verifier": ver})
        assert st == 200
        ping = {"jsonrpc": "2.0", "id": 1, "method": "ping"}
        hdr = {"authorization": "Bearer " + tok["access_token"], "accept": "application/json, text/event-stream"}
        assert http("POST", base + "/mcp", ping, hdr)[0] != 401
        # rafraîchissement avec rotation
        st, tok2, _ = http("POST", base + "/oauth/token", form={"grant_type": "refresh_token", "refresh_token": tok["refresh_token"], "client_id": client["client_id"]})
        assert st == 200
        assert http("POST", base + "/oauth/token", form={"grant_type": "refresh_token", "refresh_token": tok["refresh_token"], "client_id": client["client_id"]})[0] == 400
        conns = http("GET", base + "/api/v1/connections", headers=dev)[1]["connections"]
        assert http("DELETE", f"{base}/api/v1/connections/{conns[0]['id']}", headers=dev)[0] == 200
        hdr["authorization"] = "Bearer " + tok2["access_token"]
        assert http("POST", base + "/mcp", ping, hdr)[0] == 401
    finally:
        srv.should_exit = True


def test_local_mcp_stdio_imports_inbox_zip(synthetic, tmp_path):
    """Mode confidentialité : le zip déposé dans le dossier surveillé est importé et analysable via MCP stdio."""
    from mcp import Client, StdioServerParameters

    store = LocalStore(tmp_path / "src")
    p, _ = make_project(store, synthetic)
    _, data = p.export_zip()
    inbox = tmp_path / "Telechargements"
    inbox.mkdir()
    (inbox / "bloc_2026-11-29.zip").write_bytes(data)
    env = dict(os.environ, P2C_INBOX=str(inbox), P2C_DATA_DIR=str(tmp_path / "local"), PYTHONPATH=str(ROOT))

    async def go():
        params = StdioServerParameters(command=sys.executable, args=["-m", "p2c.local"], env=env)
        async with Client(params) as c:
            r = await c.call_tool("list_projects", {})
            projects = json.loads(r.content[0].text)["projects"]
            assert len(projects) == 1 and projects[0]["photos_received"] == 7
            r = await c.call_tool("analyze_project", {"project_id": "dernier"})
            assert json.loads(r.content[0].text)["summary"]["with_pose"] == 7
            r = await c.call_tool("check_overlay", {"project_id": "dernier", "photo": "01_face", "boxes": [[100, 60, 0, 90, 60, 40]]})
            assert any(b.type == "image" for b in r.content)
    asyncio.run(go())
