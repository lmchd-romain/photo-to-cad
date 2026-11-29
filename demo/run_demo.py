#!/usr/bin/env python3
"""Démo de bout en bout, sans téléphone ni Claude : tout le parcours passe par les vraies interfaces.

1. Rendu synthétique de 7 photos dans la boîte (demo/synth.py), avec vérité terrain.
2. « Téléphone » : création de compte, puis envoi automatique photo par photo (API REST, comme l'appli).
3. « PC » : ajout du connecteur MCP dans Claude = OAuth 2.1 avec enregistrement dynamique et PKCE ;
   la page d'autorisation affiche un code que le téléphone valide (appairage par QR code).
4. « Claude » : appels des outils MCP (liste, analyse, vues, mesures, script Fusion 360).
   Les pixels que Claude pointerait sur les photos sont simulés par la projection de la vérité terrain
   avec un bruit de 1 px.
5. Comparaison des cotes mesurées avec la vérité, script Fusion exécuté contre un faux module adsk.

    python demo/run_demo.py            # sorties dans demo/out/
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import re
import secrets
import shutil
import socket
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from p2c.project import new_manifest, sha256  # noqa: E402
from p2c.storage import LocalStore  # noqa: E402

OUT = HERE / "out"


def http(method, url, body=None, headers=None, form=None):
    data = body
    h = dict(headers or {})
    if form is not None:
        data = urllib.parse.urlencode(form).encode()
        h["content-type"] = "application/x-www-form-urlencoded"
    elif isinstance(body, (dict, list)):
        data = json.dumps(body).encode()
        h["content-type"] = "application/json"
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if r.headers.get("content-type", "").startswith("application/json") else raw), r.headers
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw), e.headers
        except ValueError:
            return e.code, raw, e.headers


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def start_server(data_dir):
    import uvicorn

    from p2c.server import create_app

    port = free_port()
    base = f"http://127.0.0.1:{port}"
    app = create_app(LocalStore(data_dir), base_url=base)
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=srv.run, daemon=True).start()
    for _ in range(100):
        try:
            if http("GET", base + "/healthz")[0] == 200:
                return base, srv
        except OSError:
            time.sleep(0.1)
    raise RuntimeError("serveur non démarré")


def project_truth(truth, vid, X, rng, noise=1.0):
    v = truth["views"][vid]
    K, R, t = np.array(truth["K"]), np.array(v["R"]), np.array(v["t"])
    x = K @ (R @ np.array(X) + t)
    return (x[:2] / x[2] + rng.normal(0, noise, 2)).round(1).tolist()


async def claude_session(base, token, truth, log):
    import httpx2
    from mcp import Client
    from mcp.client.streamable_http import streamable_http_client

    rng = np.random.default_rng(7)
    hc = httpx2.AsyncClient(headers={"authorization": f"Bearer {token}"}, timeout=120)
    async with Client(streamable_http_client(base + "/mcp", http_client=hc)) as c:
        tools = sorted(t.name for t in (await c.list_tools()).tools)
        log(f"Outils MCP exposés : {', '.join(tools)}")

        async def call(name, args):
            r = await c.call_tool(name, args)
            if r.is_error:
                raise RuntimeError(f"{name}: {r.content[0].text}")
            texts = [b.text for b in r.content if b.type == "text"]
            images = [base64.b64decode(b.data) for b in r.content if b.type == "image"]
            return texts, images

        t, _ = await call("list_projects", {})
        projects = json.loads(t[0])["projects"]
        log(f"list_projects -> {len(projects)} projet(s) : {projects[0]['object']} ({projects[0]['photos_received']} photos reçues)")
        pid = projects[0]["project_id"]
        t, _ = await call("analyze_project", {"project_id": pid})
        a = json.loads(t[0])
        log(f"analyze_project -> calibration {a['calibration']['method']} (RMS {a['calibration']['rms_px']:.2f} px), "
            f"{a['summary']['with_pose']}/{a['summary']['photos']} photos situées, erreur médiane {a['summary']['median_reproj_px']:.2f} px")
        pose_err = []
        for ph in a["photos"]:
            vid = ph["photo_id"].split("_", 1)[1]
            c_true = np.array(truth["views"][vid]["center"])
            pose_err.append(float(np.linalg.norm(np.array(ph["camera_center_mm"]) - c_true)))
        log(f"Position des prises de vue vs vérité : écart moyen {np.mean(pose_err):.2f} mm, max {np.max(pose_err):.2f} mm")

        _, imgs = await call("view_photo", {"project_id": pid, "photo": "04_iso-ad", "overlay": True})
        (OUT / "vue_iso_reperes.jpg").write_bytes(imgs[0])
        _, imgs = await call("rectify_plane", {"project_id": pid, "photo": "03_dessus", "plane": "z=40", "px_per_mm": 4,
                                               "extent_mm": [80, 210, 40, 140]})
        (OUT / "dessus_redresse_z40.jpg").write_bytes(imgs[0])
        _, imgs = await call("zoom_photo", {"project_id": pid, "photo": "01_face", "u": 800, "v": 900})
        (OUT / "zoom_face.png").write_bytes(imgs[0])

        P = truth["points"]
        plan = {  # point -> vues où Claude le pointe
            "bloc_gav_h": ["01_face", "04_iso-ad", "05_iso-ag", "03_dessus"],
            "bloc_dav_h": ["01_face", "04_iso-ad", "05_iso-ag", "03_dessus"],
            "bloc_gar_h": ["05_iso-ag", "03_dessus", "07_face-haute"],
            "bloc_dar_h": ["04_iso-ad", "03_dessus", "06_iso-ard"],
            "bloc_gav_b": ["01_face", "05_iso-ag"],
            "bloc_dav_b": ["01_face", "04_iso-ad"],
            "bossage_haut_est": ["03_dessus", "04_iso-ad", "06_iso-ard"],
            "bossage_haut_ouest": ["03_dessus", "05_iso-ag", "07_face-haute"],
            "bossage_haut_sud": ["03_dessus", "01_face", "04_iso-ad"],
            "bossage_haut_nord": ["03_dessus", "06_iso-ard", "07_face-haute"],
        }
        obs = [{"label": k, "photo": ph, "u": uv[0], "v": uv[1]}
               for k, views in plan.items() for ph in views for uv in [project_truth(truth, ph.split("_", 1)[1], P[k], rng)]]
        t, _ = await call("measure_points", {"project_id": pid, "observations": obs})
        m = json.loads(t[0])
        pts = {k: np.array(v["xyz_mm"]) for k, v in m["points"].items()}
        errs = {k: float(np.linalg.norm(pts[k] - np.array(P[k]))) for k in pts}
        log(f"measure_points -> {len(pts)} points triangulés, écart 3D moyen {np.mean(list(errs.values())):.2f} mm, max {max(errs.values()):.2f} mm")

        # trou : pointé sur la vue de dessus seulement, projeté sur le plan du dessus du bossage
        o = truth["object"]
        cx, cy = o["block_min"][0] + o["block_size"][0] / 2, o["block_min"][1] + o["block_size"][1] / 2
        zt = o["block_size"][2] + o["boss_h"]
        r = o["hole_d"] / 2
        rim = [{"label": f"trou_{n}", "u": uv[0], "v": uv[1]} for n, a_ in [("e", 0), ("o", 180)]
               for uv in [project_truth(truth, "dessus", [cx + r * np.cos(np.radians(a_)), cy + r * np.sin(np.radians(a_)), zt], rng)]]
        boss_top_z = float(np.mean([pts[k][2] for k in pts if k.startswith("bossage")]))
        t, _ = await call("measure_on_plane", {"project_id": pid, "photo": "03_dessus", "plane": f"z={boss_top_z:.2f}", "pixels": rim})
        hole_d = list(json.loads(t[0])["distances_mm"].values())[0]

        L = np.mean([np.linalg.norm(pts["bloc_dav_h"] - pts["bloc_gav_h"]), np.linalg.norm(pts["bloc_dar_h"] - pts["bloc_gar_h"])])
        Pp = np.mean([np.linalg.norm(pts["bloc_gar_h"] - pts["bloc_gav_h"]), np.linalg.norm(pts["bloc_dar_h"] - pts["bloc_dav_h"])])
        Hh = np.mean([pts[k][2] for k in ("bloc_gav_h", "bloc_dav_h", "bloc_gar_h", "bloc_dar_h")])
        Hh_b = np.mean([np.linalg.norm(pts["bloc_gav_h"] - pts["bloc_gav_b"]), np.linalg.norm(pts["bloc_dav_h"] - pts["bloc_dav_b"])])
        boss_d = np.mean([np.linalg.norm(pts["bossage_haut_est"] - pts["bossage_haut_ouest"]),
                          np.linalg.norm(pts["bossage_haut_nord"] - pts["bossage_haut_sud"])])
        boss_h = boss_top_z - Hh
        boss_c = np.mean([pts[k] for k in pts if k.startswith("bossage")], axis=0)
        corner = pts["bloc_gav_h"]
        meas = {"bloc_l": L, "bloc_p": Pp, "bloc_h": (Hh + Hh_b) / 2, "boss_d": boss_d, "boss_h": boss_h, "trou_d": hole_d,
                "boss_cx": boss_c[0] - corner[0], "boss_cy": boss_c[1] - corner[1]}
        true = {"bloc_l": o["block_size"][0], "bloc_p": o["block_size"][1], "bloc_h": o["block_size"][2], "boss_d": o["boss_d"],
                "boss_h": o["boss_h"], "trou_d": o["hole_d"], "boss_cx": o["block_size"][0] / 2, "boss_cy": o["block_size"][1] / 2}
        rows = [(k, true[k], float(meas[k]), float(meas[k]) - true[k]) for k in true]
        params = {k: round(float(v) * 2) / 2 for k, v in meas.items()}  # arrondi au 0,5 mm, comme proposé à l'utilisateur
        spec = {"name": "bloc_bossage", "parameters": params, "features": [
            {"type": "box", "x": 0, "y": 0, "z": 0, "l": "bloc_l", "p": "bloc_p", "h": "bloc_h", "op": "new"},
            {"type": "cylinder", "cx": "boss_cx", "cy": "boss_cy", "z": "bloc_h", "d": "boss_d", "h": "boss_h", "op": "join"},
            {"type": "hole", "cx": "boss_cx", "cy": "boss_cy", "z": "bloc_h + boss_h", "d": "trou_d", "depth": "through"}]}
        t, _ = await call("fusion_script", {"project_id": pid, "spec": spec})
        script = t[0]
        (OUT / "bloc_bossage_fusion.py").write_text(script)
        log(f"fusion_script -> script de {len(script.splitlines())} lignes, enregistré dans le projet")
        return rows, params, pid


def mock_fusion(path):
    import importlib.util
    import types
    from unittest.mock import MagicMock

    core, fusion = MagicMock(), MagicMock()
    design = MagicMock()
    design.unitsManager.evaluateExpression.side_effect = lambda e, u: 1.0
    design.userParameters.itemByName.return_value = None
    fusion.Design.cast.return_value = design
    sk = design.rootComponent.sketches.add.return_value
    sk.profiles.count = 2
    sk.profiles.item.return_value.areaProperties.return_value.area = 1.0
    adsk = types.ModuleType("adsk")
    adsk.core, adsk.fusion = core, fusion
    saved = {k: sys.modules.get(k) for k in ("adsk", "adsk.core", "adsk.fusion")}
    sys.modules.update({"adsk": adsk, "adsk.core": core, "adsk.fusion": fusion})
    try:
        spec = importlib.util.spec_from_file_location("fusion_script", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        mod.run({})
        msg = core.Application.get.return_value.userInterface.messageBox.call_args[0][0]
        return msg, design.userParameters.add.call_count, design.rootComponent.features.extrudeFeatures.add.call_count
    finally:
        for k, v in saved.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v


def main():
    OUT.mkdir(exist_ok=True)
    lines = []

    def log(s):
        print(s)
        lines.append(s)

    from synth import main as render  # noqa: E402

    syn = Path(tempfile.mkdtemp()) / "synthetic"
    render(str(syn))
    truth = json.loads((syn / "truth.json").read_text())
    data_dir = tempfile.mkdtemp()
    base, srv = start_server(data_dir)
    log(f"Serveur cloud de test : {base}")

    # ---- téléphone : compte, puis envoi automatique photo par photo
    st, acc, _ = http("POST", base + "/api/v1/accounts", {"device": "démo"})
    assert st == 201, acc
    dev = {"authorization": f"Bearer {acc['token']}"}
    log(f"Téléphone : compte {acc['account_id']} créé (offre {acc['plan']})")
    man = new_manifest("bloc avec bossage", lighting="box-led")
    pid = man["project_id"]
    for i, (vid, v) in enumerate(truth["views"].items()):
        data = (syn / v["file"]).read_bytes()
        st, r, _ = http("PUT", f"{base}/api/v1/projects/{pid}/files/{v['file']}", data, {**dev, "content-type": "image/jpeg"})
        assert st == 200, r
        man["photos"].append({"id": Path(v["file"]).stem, "file": v["file"], "view": vid, "label": vid, "object_pose": "upright",
                              "width": truth["size"][0], "height": truth["size"][1], "bytes": len(data), "sha256": sha256(data),
                              "mime": "image/jpeg", "source": "synthetic", "captured_at": man["created_at"],
                              "target": None, "measured": None, "alignment": "unknown"})
        man["updated_at"] = man["created_at"]
        st, r, _ = http("PUT", f"{base}/api/v1/projects/{pid}/files/projet.json", man, dev)
        assert st == 200, r
    man["status"] = "complete"
    http("PUT", f"{base}/api/v1/projects/{pid}/files/projet.json", man, dev)
    log(f"Téléphone : {len(man['photos'])} photos envoyées au fil de la prise de vue, projet {pid[:8]} terminé")

    # ---- PC : ajout du connecteur dans Claude (OAuth + appairage)
    st, unauth, h = http("POST", base + "/mcp", {"jsonrpc": "2.0", "id": 1, "method": "ping"})
    assert st == 401 and "resource_metadata" in h.get("www-authenticate", ""), (st, unauth)
    st, meta, _ = http("GET", base + "/.well-known/oauth-authorization-server")
    st, client, _ = http("POST", meta["registration_endpoint"], {"client_name": "Claude", "redirect_uris": ["https://claude.ai/api/mcp/auth_callback"]})
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    q = urllib.parse.urlencode({"response_type": "code", "client_id": client["client_id"], "redirect_uri": client["redirect_uris"][0],
                                "code_challenge": challenge, "code_challenge_method": "S256", "state": "xyz", "scope": "projects:read"})
    st, page, _ = http("GET", meta["authorization_endpoint"] + "?" + q)
    code = re.search(r'const code = "([A-Z0-9]{8})"', page.decode()).group(1)
    (OUT / "page_autorisation.html").write_bytes(page)
    log(f"PC : Claude ouvre la page d'autorisation, qui affiche le QR code et le code {code[:4]}-{code[4:]}")
    st, info, _ = http("GET", f"{base}/api/v1/pair/{code}", headers=dev)
    st, ok, _ = http("POST", f"{base}/api/v1/pair/{code}/approve", headers=dev)
    assert ok.get("ok"), ok
    log(f"Téléphone : scan du QR, « Autoriser {info['client_name']} ? » -> validé")
    st, poll, _ = http("GET", f"{base}/oauth/authorize/poll/{code}")
    red = urllib.parse.urlparse(poll["redirect"])
    qs = urllib.parse.parse_qs(red.query)
    assert qs["state"] == ["xyz"]
    st, tok, _ = http("POST", meta["token_endpoint"], form={"grant_type": "authorization_code", "code": qs["code"][0], "client_id": client["client_id"],
                                                             "redirect_uri": client["redirect_uris"][0], "code_verifier": verifier})
    assert st == 200, tok
    log("PC : jeton OAuth obtenu (PKCE vérifié), connecteur lié au compte")
    st, conns, _ = http("GET", base + "/api/v1/connections", headers=dev)
    log(f"Espace client : {len(conns['connections'])} connexion(s) : {conns['connections'][0]['client_name']}")

    rows, params, _ = asyncio.run(claude_session(base, tok["access_token"], truth, log))

    st, z, _ = http("GET", f"{base}/api/v1/projects/{pid}/zip", headers=dev)
    (OUT / "projet_demo.zip").write_bytes(z)
    log(f"Export zip du projet : {len(z) / 1e6:.1f} Mo (même arborescence que le cloud, analyses comprises)")
    msg, nparams, nextr = mock_fusion(OUT / "bloc_bossage_fusion.py")
    log(f"Script Fusion exécuté contre un faux module adsk : {nparams} paramètres, {nextr} extrusions, message « {msg} »")
    srv.should_exit = True

    rep = ["# Démo de bout en bout photo-to-cad", "", "Généré par `python demo/run_demo.py`.", "", "## Déroulé", ""]
    rep += [f"- {s}" for s in lines]
    rep += ["", "## Cotes mesurées vs vérité terrain", "", "| Cote | Vérité (mm) | Mesure (mm) | Écart (mm) |", "| --- | ---: | ---: | ---: |"]
    rep += [f"| {k} | {t:.1f} | {m:.2f} | {d:+.2f} |" for k, t, m, d in rows]
    rep += ["", "Paramètres retenus pour Fusion 360 (arrondis au 0,5 mm) : `" + json.dumps(params) + "`", "",
            "Images : `vue_iso_reperes.jpg` (coins détectés et axes de la boîte), `dessus_redresse_z40.jpg` (vue redressée à l'échelle), "
            "`zoom_face.png` (pointage au pixel près), script : `bloc_bossage_fusion.py`."]
    (OUT / "rapport.md").write_text("\n".join(rep) + "\n")
    shutil.rmtree(data_dir, ignore_errors=True)
    print("\n".join(rep[-12:]))
    return rows


if __name__ == "__main__":
    sys.path.insert(0, str(HERE))
    main()
