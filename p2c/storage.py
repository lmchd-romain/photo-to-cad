"""Stockage clé -> octets : dossier local, ou objet S3 compatible (Cloudflare R2, Scaleway, OVH…).

Les mêmes clés servent partout, ce qui garantit qu'un projet a la même arborescence en local,
dans le cloud et dans le zip exporté :

    accounts/<compte>/projects/<projet>/projet.json
    accounts/<compte>/projects/<projet>/photos/01_face.jpg
    accounts/<compte>/projects/<projet>/analysis/analysis.json
"""
from __future__ import annotations

import os
from pathlib import Path


class Store:
    def get(self, key: str) -> bytes | None: ...
    def put(self, key: str, data: bytes, content_type: str | None = None) -> None: ...
    def delete(self, key: str) -> None: ...
    def list(self, prefix: str) -> list[str]: ...

    def delete_prefix(self, prefix: str) -> int:
        keys = self.list(prefix)
        for k in keys:
            self.delete(k)
        return len(keys)


def _safe(key: str) -> str:
    parts = key.replace("\\", "/").split("/")
    if key.startswith("/") or any(p in ("", ".", "..") for p in parts):
        raise ValueError(f"clé invalide : {key!r}")
    return key


class LocalStore(Store):
    def __init__(self, root: str | Path):
        self.root = Path(root).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _p(self, key: str) -> Path:
        return self.root / _safe(key)

    def get(self, key):
        p = self._p(key)
        return p.read_bytes() if p.is_file() else None

    def put(self, key, data, content_type=None):
        p = self._p(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(p.suffix + ".part")
        tmp.write_bytes(data)
        os.replace(tmp, p)

    def delete(self, key):
        p = self._p(key)
        if p.is_file():
            p.unlink()

    def list(self, prefix):
        base = self.root / prefix if prefix else self.root
        if base.is_file():
            return [prefix]
        if not base.is_dir():
            return []
        return sorted(str(p.relative_to(self.root)).replace(os.sep, "/") for p in base.rglob("*")
                      if p.is_file() and not p.name.endswith(".part"))


class S3Store(Store):
    """Cloudflare R2 (API S3). Variables : P2C_S3_ENDPOINT, P2C_S3_BUCKET, AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY."""

    def __init__(self, bucket: str, endpoint: str | None = None, prefix: str = ""):
        import boto3  # dépendance optionnelle, seulement pour le cloud

        self.bucket = bucket
        self.prefix = prefix
        self.s3 = boto3.client("s3", endpoint_url=endpoint, region_name="auto")

    def get(self, key):
        try:
            return self.s3.get_object(Bucket=self.bucket, Key=self.prefix + _safe(key))["Body"].read()
        except self.s3.exceptions.NoSuchKey:
            return None

    def put(self, key, data, content_type=None):
        extra = {"ContentType": content_type} if content_type else {}
        self.s3.put_object(Bucket=self.bucket, Key=self.prefix + _safe(key), Body=data, **extra)

    def delete(self, key):
        self.s3.delete_object(Bucket=self.bucket, Key=self.prefix + _safe(key))

    def list(self, prefix):
        out, token = [], None
        while True:
            kw = {"Bucket": self.bucket, "Prefix": self.prefix + prefix}
            if token:
                kw["ContinuationToken"] = token
            r = self.s3.list_objects_v2(**kw)
            out += [o["Key"][len(self.prefix):] for o in r.get("Contents", [])]
            if not r.get("IsTruncated"):
                return sorted(out)
            token = r["NextContinuationToken"]


def store_from_env() -> Store:
    if os.environ.get("P2C_S3_BUCKET"):
        return S3Store(os.environ["P2C_S3_BUCKET"], os.environ.get("P2C_S3_ENDPOINT"), os.environ.get("P2C_S3_PREFIX", ""))
    return LocalStore(os.environ.get("P2C_DATA_DIR", "~/.photo-to-cad/data"))
