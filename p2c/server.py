"""Serveur cloud photo-to-cad : comptes, réception automatique des photos, espace client et MCP distant (OAuth).

    p2c-server --port 8787                 # stockage local (P2C_DATA_DIR), pour développer
    P2C_S3_BUCKET=... p2c-server            # stockage Cloudflare R2 / S3

Variables : P2C_BASE_URL (URL publique, ex. https://app.photo-to-cad.fr), P2C_DATA_DIR, P2C_S3_*,
P2C_CORS_ORIGINS (origines autorisées pour l'appli hébergée ailleurs, séparées par des virgules),
P2C_TRIAL_DAYS (14), P2C_RETENTION_DAYS_TRIAL (30), P2C_RETENTION_DAYS_PRO (365).

Note prototype : comptes, jetons et appairages sont stockés comme des fichiers JSON dans le même
stockage que les photos. En production, passer ces petites tables sur une base (Cloudflare D1, Postgres).
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import html
import io
import json
import os
import secrets
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode, urlparse

import cv2
import numpy as np
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.routing import Mount, Route

from .mcp_tools import build_server
from .project import MANIFEST, Project, is_allowed_path, list_projects, now_iso, project_prefix, upgrade, validate, import_zip
from .storage import Store, store_from_env

ROOT = Path(__file__).resolve().parent.parent
MAX_FILE = 30 * 1024 * 1024
MAX_FILES_PER_PROJECT = 80
ACCESS_TTL = 3600
REFRESH_TTL = 90 * 86400
DEVICE_TTL = 365 * 86400
PAIR_TTL = 600
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
SCOPES = "projects:read projects:write"
# Crédits de génération dans l'appli (voir docs/offres-et-paiement.md) : un modèle complet coûte 2 crédits,
# une retouche 1 crédit. Crédits inclus chaque mois selon l'offre ; les packs achetés s'ajoutent et n'expirent pas.
GEN_COST = {"full": 2, "edit": 1}
INCLUDED_CREDITS = {"free": 0, "trial": 4, "pro": 20}


def _now() -> int:
    return int(time.time())


def _iso(ts: int | None) -> str | None:
    return None if ts is None else datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _h(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def err(status: int, error: str, detail: str = "", headers: dict | None = None) -> JSONResponse:
    return JSONResponse({"error": error, "detail": detail}, status_code=status, headers=headers)


class Auth:
    """Comptes, jetons, appairages par QR code et serveur d'autorisation OAuth 2.1 (PKCE, enregistrement dynamique)."""

    def __init__(self, store: Store):
        self.s = store
        self.trial_days = int(os.environ.get("P2C_TRIAL_DAYS", "14"))

    # --- petits accès JSON
    def _get(self, key):
        raw = self.s.get(key)
        return json.loads(raw) if raw else None

    def _put(self, key, obj):
        self.s.put(key, json.dumps(obj).encode(), "application/json")

    # --- comptes
    def create_account(self, email: str | None = None) -> dict:
        acc = {"account_id": uuid.uuid4().hex[:20], "email": email, "created_at": _now(), "plan": "trial",
               "trial_ends_at": _now() + self.trial_days * 86400}
        self._put(f"auth/accounts/{acc['account_id']}.json", acc)
        return acc

    def account(self, account_id: str) -> dict | None:
        acc = self._get(f"auth/accounts/{account_id}.json")
        if acc and acc["plan"] == "trial" and acc.get("trial_ends_at", 0) < _now():
            acc["plan"] = "free"
            self._put(f"auth/accounts/{account_id}.json", acc)
        return acc

    def can_sync(self, acc: dict) -> bool:
        return acc["plan"] in ("trial", "pro")

    def retention_days(self, acc: dict) -> int:
        return int(os.environ.get("P2C_RETENTION_DAYS_PRO" if acc["plan"] == "pro" else "P2C_RETENTION_DAYS_TRIAL",
                                  "365" if acc["plan"] == "pro" else "30"))

    # --- crédits
    def credits(self, acc: dict) -> dict:
        now = _now()
        start = acc.get("credits_period_start") or acc["created_at"]
        if now - start >= 30 * 86400:  # nouvelle période mensuelle
            start += ((now - start) // (30 * 86400)) * 30 * 86400
            acc["credits_period_start"], acc["credits_used_period"] = start, 0
            self._put(f"auth/accounts/{acc['account_id']}.json", acc)
        included = INCLUDED_CREDITS.get(acc["plan"], 0)
        left = max(0, included - acc.get("credits_used_period", 0))
        pack = acc.get("pack_balance", 0)
        return {"balance": left + pack, "included_monthly": included, "included_left": left, "pack_balance": pack,
                "renews_at": _iso(start + 30 * 86400), "costs": GEN_COST}

    def debit(self, acc: dict, n: int, reason: str, ref: str | None = None) -> dict:
        c = self.credits(acc)
        if c["balance"] < n:
            raise ValueError("crédits insuffisants")
        from_included = min(n, c["included_left"])
        acc["credits_used_period"] = acc.get("credits_used_period", 0) + from_included
        acc["pack_balance"] = acc.get("pack_balance", 0) - (n - from_included)
        self._put(f"auth/accounts/{acc['account_id']}.json", acc)
        self._put(f"auth/ledger/{acc['account_id']}/{_now()}-{secrets.token_hex(3)}.json",
                  {"delta": -n, "reason": reason, "ref": ref, "at": _now()})
        return self.credits(acc)

    def refund(self, acc: dict, n: int, reason: str, ref: str | None = None) -> None:
        acc["pack_balance"] = acc.get("pack_balance", 0) + n
        self._put(f"auth/accounts/{acc['account_id']}.json", acc)
        self._put(f"auth/ledger/{acc['account_id']}/{_now()}-{secrets.token_hex(3)}.json",
                  {"delta": n, "reason": reason, "ref": ref, "at": _now()})

    # --- jetons
    def issue(self, account_id: str, kind: str, ttl: int, **extra) -> str:
        tok = f"p2c_{kind[:3]}_" + secrets.token_urlsafe(32)
        self._put(f"auth/tokens/{_h(tok)}.json", {"account_id": account_id, "kind": kind, "created_at": _now(),
                                                   "expires_at": _now() + ttl, **extra})
        return tok

    def check(self, token: str | None, kinds: tuple[str, ...]) -> dict | None:
        if not token:
            return None
        rec = self._get(f"auth/tokens/{_h(token)}.json")
        if not rec or rec["kind"] not in kinds or rec["expires_at"] < _now():
            return None
        if rec.get("connection_id"):
            conn = self._get(f"auth/connections/{rec['account_id']}/{rec['connection_id']}.json")
            if not conn:
                return None  # connexion révoquée
            if _now() - conn.get("last_used_at", 0) > 300:
                conn["last_used_at"] = _now()
                self._put(f"auth/connections/{rec['account_id']}/{rec['connection_id']}.json", conn)
        return rec

    def revoke(self, token: str) -> None:
        self.s.delete(f"auth/tokens/{_h(token)}.json")

    # --- appairage par QR code (OAuth du connecteur ou connexion web)
    def new_pairing(self, kind: str, **data) -> str:
        code = "".join(secrets.choice(ALPHABET) for _ in range(8))
        self._put(f"auth/pairings/{code}.json", {"kind": kind, "status": "pending", "created_at": _now(),
                                                  "expires_at": _now() + PAIR_TTL, **data})
        return code

    def pairing(self, code: str) -> dict | None:
        code = code.upper().replace("-", "").replace(" ", "")
        if len(code) != 8 or any(c not in ALPHABET for c in code):
            return None
        p = self._get(f"auth/pairings/{code}.json")
        if p and p["expires_at"] < _now() and p["status"] == "pending":
            p["status"] = "expired"
        return p

    def update_pairing(self, code: str, p: dict) -> None:
        self._put(f"auth/pairings/{code.upper().replace('-', '')}.json", p)

    # --- OAuth
    def register_client(self, meta: dict) -> dict:
        uris = meta.get("redirect_uris") or []
        if not uris or not all(isinstance(u, str) and (u.startswith("https://") or urlparse(u).hostname in ("localhost", "127.0.0.1")) for u in uris):
            raise ValueError("redirect_uris doit contenir des URL https (ou localhost)")
        c = {"client_id": "p2c-client-" + secrets.token_urlsafe(12), "client_name": str(meta.get("client_name") or "Client MCP")[:80],
             "redirect_uris": uris, "client_id_issued_at": _now(), "token_endpoint_auth_method": "none",
             "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"]}
        self._put(f"auth/clients/{c['client_id']}.json", c)
        return c

    def client(self, client_id: str) -> dict | None:
        if not client_id or "/" in client_id:
            return None
        return self._get(f"auth/clients/{client_id}.json")

    def new_connection(self, account_id: str, client: dict) -> dict:
        conn = {"id": uuid.uuid4().hex[:16], "client_id": client["client_id"], "client_name": client["client_name"],
                "created_at": _now(), "last_used_at": _now(), "scopes": SCOPES.split()}
        self._put(f"auth/connections/{account_id}/{conn['id']}.json", conn)
        return conn

    def connections(self, account_id: str) -> list[dict]:
        out = []
        for k in self.s.list(f"auth/connections/{account_id}/"):
            c = self._get(k)
            out.append({**c, "created_at": _iso(c["created_at"]), "last_used_at": _iso(c.get("last_used_at"))})
        return sorted(out, key=lambda c: c["created_at"], reverse=True)

    def delete_connection(self, account_id: str, cid: str) -> bool:
        key = f"auth/connections/{account_id}/{cid}.json"
        if not self.s.get(key):
            return False
        self.s.delete(key)
        return True

    def issue_oauth_tokens(self, account_id: str, client_id: str, connection_id: str) -> dict:
        at = self.issue(account_id, "mcp_access", ACCESS_TTL, client_id=client_id, connection_id=connection_id)
        rt = self.issue(account_id, "mcp_refresh", REFRESH_TTL, client_id=client_id, connection_id=connection_id)
        return {"access_token": at, "token_type": "Bearer", "expires_in": ACCESS_TTL, "refresh_token": rt, "scope": SCOPES}


# ------------------------------------------------------------------ application
def create_app(store: Store | None = None, base_url: str | None = None) -> Starlette:
    store = store or store_from_env()
    auth = Auth(store)
    base_env = base_url or os.environ.get("P2C_BASE_URL")

    def base(request: Request) -> str:
        return (base_env or str(request.base_url)).rstrip("/")

    def bearer(request: Request) -> str | None:
        h = request.headers.get("authorization", "")
        return h[7:].strip() if h.lower().startswith("bearer ") else None

    def user(request: Request, kinds=("device", "web")) -> dict | None:
        rec = auth.check(bearer(request), kinds) or auth.check(request.cookies.get("p2c_session"), ("web",) if "web" in kinds else ())
        if not rec:
            return None
        return auth.account(rec["account_id"])

    def need_user(request: Request):
        acc = user(request)
        if not acc:
            return None, err(401, "unauthorized", "jeton manquant ou expiré")
        return acc, None

    def proj(acc: dict, pid: str) -> Project:
        if not pid.replace("-", "").isalnum() or len(pid) > 64:
            raise ValueError("identifiant de projet invalide")
        return Project(store, project_prefix(acc["account_id"], pid))

    def photo_urls(request, pid, f):
        u = f"{base(request)}/api/v1/projects/{pid}/files/{f}"
        return u, u + "?w=320"

    # ---------------- comptes
    async def create_account(request: Request):
        body = {}
        if request.headers.get("content-type", "").startswith("application/json"):
            body = await request.json()
        acc = auth.create_account(body.get("email"))
        tok = auth.issue(acc["account_id"], "device", DEVICE_TTL, device=str(body.get("device", ""))[:120])
        return JSONResponse({"account_id": acc["account_id"], "token": tok, "plan": acc["plan"],
                             "trial_ends_at": _iso(acc["trial_ends_at"])}, status_code=201)

    async def me(request: Request):
        acc, e = need_user(request)
        if e:
            return e
        used = sum(len(store.get(k) or b"") for k in store.list(f"accounts/{acc['account_id']}/")) if request.query_params.get("usage") else None
        return JSONResponse({"account_id": acc["account_id"], "email": acc.get("email"), "plan": acc["plan"],
                             "trial_ends_at": _iso(acc.get("trial_ends_at")),
                             "quota": {"retention_days": auth.retention_days(acc), "max_projects": None if acc["plan"] == "pro" else 50,
                                       "storage_bytes_used": used}, "cloud_sync": auth.can_sync(acc)})

    # ---------------- projets
    async def projects(request: Request):
        acc, e = need_user(request)
        if e:
            return e
        out = []
        for p in list_projects(store, acc["account_id"]):
            s = p.summary()
            first = next((ph["file"] for ph in p.manifest["photos"]), None)
            s["thumb_url"] = photo_urls(request, p.id, first)[1] if first else None
            out.append(s)
        return JSONResponse({"projects": out})

    async def project_detail(request: Request):
        acc, e = need_user(request)
        if e:
            return e
        p = proj(acc, request.path_params["pid"])
        if not p.exists():
            return err(404, "not_found", "projet introuvable")
        m = p.manifest
        photos = []
        for ph in m["photos"]:
            url, thumb = photo_urls(request, p.id, ph["file"])
            photos.append({k: ph.get(k) for k in ("id", "file", "view", "label", "width", "height", "captured_at", "target", "measured", "object_pose")}
                          | {"url": url, "thumb_url": thumb})
        measurements = []
        model = p.read("analysis/model.json")
        if model:
            for k, v in (json.loads(model).get("parameters") or {}).items():
                if isinstance(v, (int, float)):
                    measurements.append({"name": k, "value_mm": v, "uncertainty_mm": None})
        return JSONResponse({**p.summary(), "manifest": m, "photos": photos, "measurements": measurements})

    async def put_file(request: Request):
        acc = user(request, ("device",))
        if not acc:
            return err(401, "unauthorized", "jeton d'appareil requis")
        if not auth.can_sync(acc):
            return err(402, "plan_required", "l'envoi automatique fait partie de l'offre payante ; exporter le zip en attendant")
        pid, path = request.path_params["pid"], request.path_params["path"]
        if not is_allowed_path(path) or path.startswith("analysis/"):
            return err(400, "bad_path", path)
        try:
            p = proj(acc, pid)
        except ValueError as ex:
            return err(400, "bad_project_id", str(ex))
        data = await request.body()
        if len(data) > MAX_FILE:
            return err(413, "too_large", f"maximum {MAX_FILE // 1048576} Mo par fichier")
        if path == MANIFEST:
            try:
                m = upgrade(json.loads(data))
            except (ValueError, json.JSONDecodeError) as ex:
                return err(400, "bad_manifest", str(ex))
            errs = validate(m)
            if m.get("project_id") != pid:
                errs.append("project_id ne correspond pas à l'URL")
            if errs:
                return err(400, "bad_manifest", " ; ".join(errs))
            m["received_at"] = now_iso()
            data = json.dumps(m, indent=2, ensure_ascii=False).encode()
        elif len(p.files()) >= MAX_FILES_PER_PROJECT:
            return err(413, "too_many_files", f"maximum {MAX_FILES_PER_PROJECT} fichiers par projet")
        p.write(path, data, request.headers.get("content-type"))
        return JSONResponse({"ok": True, "path": path, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()})

    async def get_file(request: Request):
        acc, e = need_user(request)
        if e:
            return e
        p = proj(acc, request.path_params["pid"])
        path = request.path_params["path"]
        if not is_allowed_path(path):
            return err(400, "bad_path", path)
        data = p.read(path)
        if data is None:
            return err(404, "not_found", path)
        w = request.query_params.get("w")
        if w and path.startswith(("photos/", "analysis/")):
            img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
            if img is not None:
                s = min(1.0, int(w) / max(img.shape[:2]))
                img = cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
                return Response(cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 80])[1].tobytes(), media_type="image/jpeg",
                                headers={"cache-control": "private, max-age=3600"})
        ext = path.rsplit(".", 1)[-1].lower()
        mt = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "json": "application/json", "py": "text/x-python",
              "mp4": "video/mp4", "mov": "video/quicktime", "webm": "video/webm"}.get(ext, "application/octet-stream")
        return Response(data, media_type=mt, headers={"cache-control": "private, max-age=3600"})

    async def project_zip(request: Request):
        acc, e = need_user(request)
        if e:
            return e
        p = proj(acc, request.path_params["pid"])
        if not p.exists():
            return err(404, "not_found", "projet introuvable")
        name, data = p.export_zip()
        return Response(data, media_type="application/zip", headers={"content-disposition": f'attachment; filename="{name}"'})

    async def project_delete(request: Request):
        acc, e = need_user(request)
        if e:
            return e
        p = proj(acc, request.path_params["pid"])
        n = store.delete_prefix(p.prefix)
        return JSONResponse({"deleted_files": n}) if n else err(404, "not_found", "projet introuvable")

    async def project_import(request: Request):
        acc, e = need_user(request)
        if e:
            return e
        if not auth.can_sync(acc):
            return err(402, "plan_required", "l'import dans le cloud fait partie de l'offre payante")
        data = await request.body()
        if len(data) > 400 * 1048576:
            return err(413, "too_large", "zip trop lourd")
        try:
            p = import_zip(store, acc["account_id"], data)
        except (ValueError, KeyError) as ex:
            return err(400, "bad_zip", str(ex))
        return JSONResponse(p.summary(), status_code=201)

    # ---------------- appairage depuis l'appli
    async def pair_info(request: Request):
        acc = user(request, ("device",))
        if not acc:
            return err(401, "unauthorized", "jeton d'appareil requis")
        p = auth.pairing(request.path_params["code"])
        if not p:
            return err(404, "not_found", "code inconnu")
        name = (auth.client(p.get("client_id", "")) or {}).get("client_name") if p["kind"] == "oauth" else "Navigateur web"
        return JSONResponse({"kind": p["kind"], "status": p["status"], "client_name": name, "expires_at": _iso(p["expires_at"])})

    async def pair_approve(request: Request):
        acc = user(request, ("device",))
        if not acc:
            return err(401, "unauthorized", "jeton d'appareil requis")
        code = request.path_params["code"].upper().replace("-", "")
        p = auth.pairing(code)
        if not p or p["status"] != "pending":
            return err(410, "expired", "code expiré ou déjà utilisé")
        if p["kind"] == "oauth" and acc["plan"] not in ("trial", "pro"):
            return err(402, "plan_required", "le connecteur Claude distant fait partie de l'offre payante")
        p["status"] = "approved"
        p["account_id"] = acc["account_id"]
        auth.update_pairing(code, p)
        return JSONResponse({"ok": True, "kind": p["kind"]})

    # ---------------- connexion web par QR code
    async def web_start(request: Request):
        code = auth.new_pairing("web")
        return JSONResponse({"code": f"{code[:4]}-{code[4:]}", "qr_url": f"{base(request)}/capture/#lier={code}",
                             "expires_at": _iso(_now() + PAIR_TTL)})

    async def web_poll(request: Request):
        code = request.path_params["code"].upper().replace("-", "")
        p = auth.pairing(code)
        if not p or p["kind"] != "web":
            return err(404, "not_found", "code inconnu")
        if p["status"] != "approved":
            return JSONResponse({"status": p["status"]})
        tok = auth.issue(p["account_id"], "web", 30 * 86400)
        p["status"] = "used"
        auth.update_pairing(code, p)
        r = JSONResponse({"status": "approved"})
        r.set_cookie("p2c_session", tok, max_age=30 * 86400, httponly=True, secure=base(request).startswith("https"), samesite="lax")
        return r

    async def logout(request: Request):
        t = request.cookies.get("p2c_session")
        if t:
            auth.revoke(t)
        r = JSONResponse({"ok": True})
        r.delete_cookie("p2c_session")
        return r

    async def connections(request: Request):
        acc, e = need_user(request)
        if e:
            return e
        return JSONResponse({"connections": auth.connections(acc["account_id"])})

    async def connection_delete(request: Request):
        acc, e = need_user(request)
        if e:
            return e
        ok = auth.delete_connection(acc["account_id"], request.path_params["cid"])
        return JSONResponse({"ok": True}) if ok else err(404, "not_found", "connexion inconnue")

    async def credits(request: Request):
        acc, e = need_user(request)
        if e:
            return e
        return JSONResponse(auth.credits(acc))

    async def generations(request: Request):
        acc, e = need_user(request)
        if e:
            return e
        pid = request.query_params.get("project_id")
        out = []
        for k in store.list(f"accounts/{acc['account_id']}/generations/"):
            g = json.loads(store.get(k))
            if not pid or g.get("project_id") == pid:
                out.append(g)
        return JSONResponse({"generations": sorted(out, key=lambda g: g["created_at"], reverse=True)})

    async def generation_create(request: Request):
        """Génération du modèle dans l'appli (STEP + STL) : contrôle des crédits en place, moteur à venir.
        Le moteur (API Claude + CadQuery, boucle de validation par superposition sur les photos) débitera
        GEN_COST[kind] au lancement et remboursera en cas d'échec ; il notera tokens et coût réels dans la génération."""
        acc, e = need_user(request)
        if e:
            return e
        body = await request.json() if request.headers.get("content-type", "").startswith("application/json") else {}
        kind = body.get("kind", "full")
        if kind not in GEN_COST:
            return err(400, "bad_kind", "kind = full ou edit")
        p = proj(acc, request.path_params["pid"])
        if not p.exists():
            return err(404, "not_found", "projet introuvable")
        c = auth.credits(acc)
        if c["balance"] < GEN_COST[kind]:
            return err(402, "insufficient_credits", f"{GEN_COST[kind]} crédit(s) nécessaires, solde {c['balance']}")
        return err(501, "not_implemented", "génération dans l'appli : prochaine étape (le connecteur Claude fonctionne déjà)")

    async def waitlist(request: Request):
        body = await request.json()
        email = str(body.get("email", "")).strip()[:200]
        if "@" not in email:
            return err(400, "bad_email", "adresse e-mail invalide")
        rec = {"email": email, "interests": body.get("interests", [])[:10], "kickstarter": bool(body.get("kickstarter")),
               "source": str(body.get("source", ""))[:80], "at": _now()}
        store.put(f"waitlist/{_h(email.lower())}.json", json.dumps(rec).encode(), "application/json")
        return JSONResponse({"ok": True}, status_code=201)

    async def billing(request: Request):
        return err(501, "not_implemented", "paiement Stripe à venir (voir docs/offres-et-paiement.md)")

    # ---------------- OAuth 2.1 pour le connecteur MCP
    async def prm(request: Request):
        b = base(request)
        return JSONResponse({"resource": f"{b}/mcp", "authorization_servers": [b], "scopes_supported": SCOPES.split(),
                             "bearer_methods_supported": ["header"], "resource_name": "photo-to-cad"})

    async def asm(request: Request):
        b = base(request)
        return JSONResponse({"issuer": b, "authorization_endpoint": f"{b}/oauth/authorize", "token_endpoint": f"{b}/oauth/token",
                             "registration_endpoint": f"{b}/oauth/register", "revocation_endpoint": f"{b}/oauth/revoke",
                             "response_types_supported": ["code"], "grant_types_supported": ["authorization_code", "refresh_token"],
                             "code_challenge_methods_supported": ["S256"], "token_endpoint_auth_methods_supported": ["none"],
                             "scopes_supported": SCOPES.split()})

    async def register(request: Request):
        try:
            c = auth.register_client(await request.json())
        except (ValueError, json.JSONDecodeError) as ex:
            return JSONResponse({"error": "invalid_client_metadata", "error_description": str(ex)}, status_code=400)
        return JSONResponse(c, status_code=201)

    async def authorize(request: Request):
        q = request.query_params
        client = auth.client(q.get("client_id", ""))
        if not client or q.get("redirect_uri") not in client["redirect_uris"]:
            return HTMLResponse("<h1>Client ou adresse de retour inconnus</h1>", status_code=400)
        if q.get("response_type") != "code" or q.get("code_challenge_method") != "S256" or not q.get("code_challenge"):
            sep = "&" if "?" in q["redirect_uri"] else "?"
            return RedirectResponse(q["redirect_uri"] + sep + urlencode({"error": "invalid_request", "state": q.get("state", "")}), 302)
        code = auth.new_pairing("oauth", client_id=client["client_id"], redirect_uri=q["redirect_uri"], state=q.get("state"),
                                code_challenge=q["code_challenge"], scope=q.get("scope") or SCOPES)
        return HTMLResponse(authorize_page(base(request), client["client_name"], code))

    async def authorize_poll(request: Request):
        code = request.path_params["code"].upper()
        p = auth.pairing(code)
        if not p or p["kind"] != "oauth":
            return err(404, "not_found", "code inconnu")
        if p["status"] != "approved":
            return JSONResponse({"status": p["status"]})
        client = auth.client(p["client_id"])
        conn = auth.new_connection(p["account_id"], client)
        ac = secrets.token_urlsafe(32)
        auth._put(f"auth/codes/{_h(ac)}.json", {"account_id": p["account_id"], "client_id": p["client_id"], "redirect_uri": p["redirect_uri"],
                                                "code_challenge": p["code_challenge"], "connection_id": conn["id"], "expires_at": _now() + 120})
        p["status"] = "used"
        auth.update_pairing(code, p)
        sep = "&" if "?" in p["redirect_uri"] else "?"
        return JSONResponse({"status": "approved", "redirect": p["redirect_uri"] + sep + urlencode({"code": ac, "state": p.get("state") or ""})})

    async def token(request: Request):
        form = await request.form()
        gt = form.get("grant_type")
        bad = lambda d: JSONResponse({"error": "invalid_grant", "error_description": d}, status_code=400)  # noqa: E731
        if gt == "authorization_code":
            key = f"auth/codes/{_h(str(form.get('code', '')))}.json"
            rec = auth._get(key)
            if not rec or rec["expires_at"] < _now():
                return bad("code invalide ou expiré")
            store.delete(key)  # usage unique
            if form.get("client_id") != rec["client_id"] or form.get("redirect_uri") != rec["redirect_uri"]:
                return bad("client ou redirect_uri différent")
            verifier = str(form.get("code_verifier", ""))
            chal = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
            if chal != rec["code_challenge"]:
                return bad("PKCE : code_verifier incorrect")
            return JSONResponse(auth.issue_oauth_tokens(rec["account_id"], rec["client_id"], rec["connection_id"]),
                                headers={"cache-control": "no-store"})
        if gt == "refresh_token":
            rt = str(form.get("refresh_token", ""))
            rec = auth.check(rt, ("mcp_refresh",))
            if not rec or rec.get("client_id") != form.get("client_id"):
                return bad("refresh_token invalide")
            auth.revoke(rt)  # rotation
            return JSONResponse(auth.issue_oauth_tokens(rec["account_id"], rec["client_id"], rec["connection_id"]),
                                headers={"cache-control": "no-store"})
        return JSONResponse({"error": "unsupported_grant_type"}, status_code=400)

    async def revoke(request: Request):
        form = await request.form()
        auth.revoke(str(form.get("token", "")))
        return Response(status_code=200)

    # ---------------- pages statiques
    async def capture_page(request: Request):
        f = ROOT / "capture" / "index.html"
        return FileResponse(f, media_type="text/html") if f.exists() else err(404, "not_found", "capture/index.html absent")

    async def capture_redirect(request: Request):
        return RedirectResponse("/capture/", 308)

    async def home(request: Request):
        web = ROOT / "web" / "index.html"
        if web.exists():
            return FileResponse(web, media_type="text/html")
        return HTMLResponse(f"<!doctype html><meta charset=utf-8><title>photo-to-cad</title><body style='font-family:system-ui;max-width:40em;margin:3em auto'>"
                            f"<h1>photo-to-cad</h1><p><a href='/capture/'>Appli de capture</a></p>"
                            f"<p>Connecteur Claude (MCP) : <code>{html.escape(base(request))}/mcp</code></p></body>")

    async def web_static(request: Request):
        web = (ROOT / "web").resolve()
        f = (web / request.path_params["path"]).resolve()
        if web.is_dir() and f.is_file() and web in f.parents:
            return FileResponse(f)
        return err(404, "not_found", request.url.path)

    async def health(request: Request):
        return JSONResponse({"ok": True, "time": now_iso()})

    # ---------------- MCP distant
    def account_of(ctx) -> str:
        headers = None
        try:
            headers = ctx.headers  # SDK 2.x
        except Exception:  # noqa: BLE001
            pass
        if headers is None:
            headers = getattr(ctx.request_context.request, "headers", None)
        acc = headers.get("x-p2c-account") if headers else None
        if not acc:
            raise PermissionError("non authentifié")
        return acc

    kw = {}
    try:
        from mcp.server.transport_security import TransportSecuritySettings
        kw["transport_security"] = TransportSecuritySettings(enable_dns_rebinding_protection=False)
    except ImportError:  # pragma: no cover
        pass
    mcp = build_server(lambda: store, account_of)
    mcp_app = mcp.streamable_http_app(streamable_http_path="/mcp", stateless_http=True, json_response=True, **kw)

    api = "/api/v1"
    routes = [
        Route("/", home), Route("/healthz", health),
        Route("/capture", capture_redirect), Route("/capture/", capture_page),
        Route(f"{api}/accounts", create_account, methods=["POST"]),
        Route(f"{api}/me", me),
        Route(f"{api}/projects", projects),
        Route(f"{api}/projects/import", project_import, methods=["POST"]),
        Route(f"{api}/projects/{{pid}}", project_detail, methods=["GET"]),
        Route(f"{api}/projects/{{pid}}", project_delete, methods=["DELETE"]),
        Route(f"{api}/projects/{{pid}}/zip", project_zip),
        Route(f"{api}/projects/{{pid}}/files/{{path:path}}", put_file, methods=["PUT"]),
        Route(f"{api}/projects/{{pid}}/files/{{path:path}}", get_file, methods=["GET"]),
        Route(f"{api}/pair/{{code}}", pair_info),
        Route(f"{api}/pair/{{code}}/approve", pair_approve, methods=["POST"]),
        Route(f"{api}/auth/web/start", web_start, methods=["POST"]),
        Route(f"{api}/auth/web/{{code}}", web_poll),
        Route(f"{api}/auth/logout", logout, methods=["POST"]),
        Route(f"{api}/connections", connections),
        Route(f"{api}/connections/{{cid}}", connection_delete, methods=["DELETE"]),
        Route(f"{api}/credits", credits),
        Route(f"{api}/generations", generations),
        Route(f"{api}/projects/{{pid}}/generations", generation_create, methods=["POST"]),
        Route(f"{api}/waitlist", waitlist, methods=["POST"]),
        Route(f"{api}/billing/invoices", billing),
        Route(f"{api}/billing/credits", billing, methods=["POST"]),
        Route(f"{api}/auth/web/magic-link", billing, methods=["POST"]),
        Route(f"{api}/billing/checkout", billing, methods=["POST"]),
        Route(f"{api}/billing/portal", billing, methods=["POST"]),
        Route("/.well-known/oauth-protected-resource", prm),
        Route("/.well-known/oauth-protected-resource/mcp", prm),
        Route("/.well-known/oauth-authorization-server", asm),
        Route("/oauth/register", register, methods=["POST"]),
        Route("/oauth/authorize", authorize),
        Route("/oauth/authorize/poll/{code}", authorize_poll),
        Route("/oauth/token", token, methods=["POST"]),
        Route("/oauth/revoke", revoke, methods=["POST"]),
        Route("/{path:path}", web_static, methods=["GET"]),
        Mount("/", app=mcp_app),
    ]
    origins = [o for o in os.environ.get("P2C_CORS_ORIGINS", "").split(",") if o]
    middleware = [Middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "PUT", "POST", "DELETE"],
                             allow_headers=["authorization", "content-type"], expose_headers=["www-authenticate"])] if origins else []
    app = Starlette(routes=routes, middleware=middleware, lifespan=lambda a: mcp_app.router.lifespan_context(a))
    app.state.auth = auth
    app.state.store = store
    app.state.mcp_app = mcp_app
    return McpAuthGate(app, auth, lambda scope: base_env)


class McpAuthGate:
    """Protège /mcp : jeton OAuth obligatoire, compte transmis à l'outil par un en-tête interne."""

    def __init__(self, app, auth: Auth, base_of):
        self.app, self.auth, self.base_of = app, auth, base_of
        self.state = app.state

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["path"].rstrip("/") == "/mcp":
            headers = [(k, v) for k, v in scope["headers"] if k.lower() != b"x-p2c-account"]
            authz = dict(headers).get(b"authorization", b"").decode()
            tok = authz[7:].strip() if authz.lower().startswith("bearer ") else None
            rec = self.auth.check(tok, ("mcp_access",))
            if not rec:
                host = dict(headers).get(b"host", b"localhost").decode()
                proto = "https" if scope.get("scheme") == "https" else "http"
                b = (self.base_of(scope) or f"{proto}://{host}").rstrip("/")
                resp = JSONResponse({"error": "invalid_token", "error_description": "connecter le compte photo-to-cad"}, status_code=401,
                                    headers={"www-authenticate": f'Bearer resource_metadata="{b}/.well-known/oauth-protected-resource"'})
                await resp(scope, receive, send)
                return
            headers.append((b"x-p2c-account", rec["account_id"].encode()))
            await self.state.mcp_app(dict(scope, headers=headers), receive, send)
            return
        await self.app(scope, receive, send)


def authorize_page(base: str, client_name: str, code: str) -> str:
    import qrcode
    import qrcode.image.svg

    url = f"{base}/capture/#lier={code}"
    svg = qrcode.make(url, image_factory=qrcode.image.svg.SvgPathImage, box_size=12, border=2).to_string().decode()
    nice = f"{code[:4]}-{code[4:]}"
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Connecter photo-to-cad</title><style>
:root{{--bg:#f6f5f2;--ink:#1d1d1b;--mut:#6b6a66;--acc:#0b6e4f}}
@media (prefers-color-scheme:dark){{:root{{--bg:#151514;--ink:#eeede9;--mut:#a3a29d;--acc:#4fc79c}}}}
body{{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,sans-serif;display:grid;place-items:center;min-height:100vh}}
main{{max-width:30em;padding:24px 16px;text-align:center}} .qr{{background:#fff;display:inline-block;padding:10px;border-radius:12px;width:240px}}
.qr svg{{width:100%;height:auto}} code{{font-size:1.6em;letter-spacing:.12em;font-weight:700}} p{{color:var(--mut)}} b{{color:var(--ink)}}
.ok{{color:var(--acc);font-weight:600}}</style></head><body><main>
<h1>Connecter vos projets à {html.escape(client_name)}</h1>
<p>Ouvrez l'appli <b>photo-to-cad</b> sur votre téléphone, puis scannez ce code avec l'appareil photo.</p>
<div class="qr">{svg}</div>
<p>Ou saisissez ce code dans l'appli, menu <b>Connecter Claude</b> :</p><code>{nice}</code>
<p id="st">En attente de validation sur le téléphone…</p></main>
<script>
const code = {json.dumps(code)};
async function poll() {{
  try {{
    const r = await fetch("/oauth/authorize/poll/" + code); const j = await r.json();
    if (j.status === "approved" && j.redirect) {{ document.getElementById("st").innerHTML = '<span class="ok">Validé. Retour vers Claude…</span>'; location.href = j.redirect; return; }}
    if (j.status === "expired" || r.status === 404) {{ document.getElementById("st").textContent = "Code expiré : relancez la connexion depuis Claude."; return; }}
  }} catch (e) {{}}
  setTimeout(poll, 1500);
}}
poll();
</script></body></html>"""


def main(argv=None):
    ap = argparse.ArgumentParser(description="Serveur cloud photo-to-cad")
    ap.add_argument("--host", default=os.environ.get("HOST", "0.0.0.0"))
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8787")))
    a = ap.parse_args(argv)
    import uvicorn

    uvicorn.run(create_app(), host=a.host, port=a.port, proxy_headers=True, forwarded_allow_ips="*")


if __name__ == "__main__":
    main()
