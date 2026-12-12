"""Secrets interface. Local: macOS Keychain (keyring) -> environment -> .env file.
GCP later: Secret Manager. Secrets never leave the runtime/worker process: they are not
returned by the API, not stored in the DB or project files, and redacted from logs/errors."""
from __future__ import annotations

import os
import re
from abc import ABC, abstractmethod
from pathlib import Path

SERVICE = "storyforge"
GEMINI = "GEMINI_API_KEY"


class SecretProvider(ABC):
    @abstractmethod
    def get(self, name: str) -> str | None: ...

    def set(self, name: str, value: str) -> None:
        raise NotImplementedError

    def source(self, name: str) -> str | None:
        """Where the secret was found (for diagnostics; never the value)."""
        return None


def _read_env_file(path: Path) -> dict:
    out = {}
    if path.exists():
        for line in path.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip().strip('"').strip("'")
    return out


class LocalSecrets(SecretProvider):
    def __init__(self, root: Path, use_keyring: bool = True):
        self.root = Path(root)
        self.use_keyring = use_keyring

    def _keyring(self):
        if not self.use_keyring:
            return None
        try:
            import keyring
            return keyring
        except Exception:  # noqa: BLE001
            return None

    def _lookup(self, name):
        kr = self._keyring()
        if kr is not None:
            try:
                v = kr.get_password(SERVICE, name)
                if v:
                    return v, "keychain"
            except Exception:  # noqa: BLE001  (no backend, locked keychain, ...)
                pass
        alias = [name] + (["GOOGLE_API_KEY"] if name == GEMINI else [])
        for n in alias:
            if os.environ.get(n):
                return os.environ[n], "env"
        env = _read_env_file(self.root / ".env")
        for n in alias:
            if env.get(n):
                return env[n], ".env"
        return None, None

    def get(self, name):
        return self._lookup(name)[0]

    def source(self, name):
        return self._lookup(name)[1]

    def set(self, name, value):
        kr = self._keyring()
        if kr is None:
            raise RuntimeError("keyring is not available; install it with `pip install keyring`")
        kr.set_password(SERVICE, name, value)


class GCPSecretManager(SecretProvider):  # pragma: no cover - adapter for the GCP port
    def __init__(self, project: str | None = None):
        raise NotImplementedError("Secret Manager adapter is planned for the GCP port")


def make_secrets(spec: str, root: Path) -> SecretProvider:
    if spec in ("", "local"):
        return LocalSecrets(root)
    if spec == "gcp-secret-manager":
        return GCPSecretManager()
    raise ValueError(f"unknown secrets backend {spec!r}")


_KEYLIKE = re.compile(r"AIza[0-9A-Za-z_\-]{20,}|(?i:(api[_-]?key|token|secret)=)[^\s&\"']+")


def redact(text: str, *known: str) -> str:
    """Remove secret values (known ones and anything key-shaped) from a log line or error."""
    s = str(text)
    for k in known:
        if k:
            s = s.replace(k, "[REDACTED]")
    return _KEYLIKE.sub("[REDACTED]", s)
