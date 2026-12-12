"""Blob storage interface. Artifacts are addressed by *key* (a POSIX path-like name such as
`characters/bobo/sheet_v1.png`) plus content hash; the DB and API never hold local paths.

LocalBlobStore maps keys onto the repo folder (so the existing layout keeps working).
GCSBlobStore (later) maps the same keys onto gs://bucket/prefix/<key>.
"""
from __future__ import annotations

import hashlib
import hmac
import mimetypes
import shutil
import time
from abc import ABC, abstractmethod
from pathlib import Path, PurePosixPath


class StorageError(RuntimeError):
    pass


def clean_key(key: str) -> str:
    p = PurePosixPath(key)
    if p.is_absolute() or ".." in p.parts or not p.parts:
        raise StorageError(f"invalid storage key: {key!r}")
    return p.as_posix()


def guess_mime(key: str) -> str:
    return mimetypes.guess_type(key)[0] or "application/octet-stream"


class BlobStore(ABC):
    @abstractmethod
    def exists(self, key: str) -> bool: ...

    @abstractmethod
    def read(self, key: str) -> bytes: ...

    @abstractmethod
    def write(self, key: str, data: bytes, overwrite: bool = False) -> None: ...

    @abstractmethod
    def put_file(self, key: str, src: Path, overwrite: bool = False) -> None: ...

    @abstractmethod
    def move(self, src_key: str, dst_key: str) -> None: ...

    @abstractmethod
    def sha256(self, key: str) -> str: ...

    @abstractmethod
    def size(self, key: str) -> int: ...

    @abstractmethod
    def local_path(self, key: str) -> Path:
        """A local file for tools that need one (FFmpeg in the worker). GCS: download to a cache."""

    def copy(self, src_key: str, dst_key: str, overwrite: bool = False):
        self.write(dst_key, self.read(src_key), overwrite=overwrite)

    def list(self, prefix: str) -> list[str]:
        raise NotImplementedError


class LocalBlobStore(BlobStore):
    def __init__(self, root: Path):
        self.root = Path(root).resolve()

    def _p(self, key: str) -> Path:
        p = (self.root / clean_key(key)).resolve()
        if self.root not in p.parents:
            raise StorageError(f"key escapes storage root: {key}")
        return p

    def key_for(self, path: Path) -> str:
        try:
            return Path(path).resolve().relative_to(self.root).as_posix()
        except ValueError as e:
            raise StorageError(f"{path} is outside the storage root") from e

    def exists(self, key):
        return self._p(key).is_file()

    def read(self, key):
        return self._p(key).read_bytes()

    def write(self, key, data, overwrite=False):
        p = self._p(key)
        if p.exists() and not overwrite:
            raise StorageError(f"refusing to overwrite {key}")
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".part")
        tmp.write_bytes(data)
        tmp.replace(p)

    def put_file(self, key, src, overwrite=False):
        p = self._p(key)
        if p.exists() and not overwrite:
            raise StorageError(f"refusing to overwrite {key}")
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".part")
        shutil.copy2(src, tmp)
        tmp.replace(p)

    def move(self, src_key, dst_key):
        d = self._p(dst_key)
        if d.exists():
            raise StorageError(f"refusing to overwrite {dst_key}")
        d.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(self._p(src_key)), d)

    def sha256(self, key):
        h = hashlib.sha256()
        with self._p(key).open("rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()

    def size(self, key):
        return self._p(key).stat().st_size

    def local_path(self, key):
        return self._p(key)

    def list(self, prefix):
        base = self._p(prefix) if prefix else self.root
        if base.is_file():
            return [self.key_for(base)]
        return sorted(self.key_for(p) for p in base.rglob("*") if p.is_file()) if base.exists() else []


class GCSBlobStore(BlobStore):  # pragma: no cover - adapter for the GCP port
    """Placeholder for google-cloud-storage: same keys under gs://bucket/prefix/."""

    def __init__(self, url: str):
        raise NotImplementedError("GCS storage is planned for the GCP port; use STORYFORGE_STORAGE=local")


def make_blob_store(spec: str, root: Path) -> BlobStore:
    if spec in ("", "local"):
        return LocalBlobStore(root)
    if spec.startswith("gcs://"):
        return GCSBlobStore(spec)
    raise StorageError(f"unknown storage backend {spec!r}")


# ------------------------------------------------------------------ signed media URLs
def sign(secret: bytes, key: str, ttl: int = 3600, now: float | None = None) -> tuple[int, str]:
    exp = int((now or time.time()) + ttl)
    sig = hmac.new(secret, f"{key}|{exp}".encode(), hashlib.sha256).hexdigest()
    return exp, sig


def verify_signature(secret: bytes, key: str, exp: int, sig: str, now: float | None = None) -> bool:
    if exp < (now or time.time()):
        return False
    good = hmac.new(secret, f"{key}|{exp}".encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(good, sig)
