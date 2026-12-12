"""Immutable artifact store (blueprint 12).

An *artifact* is a logical thing ("character.bobo.sheet", "episode.ep00-flow-test.shot.sc1_sh1.keyframe").
A *version* is one immutable generation: bytes (blob key + sha256) and/or JSON content, the exact
input versions it was made from, and the agent/model/prompt hash/params/usage/cost that made it.

The artifact's *working key* (e.g. characters/bobo/sheet_v1.png, episodes/x/keyframes/sc1_sh1.png)
always holds the committed version, so the legacy Studio and pipeline keep working. Other versions
are stored next to it under `versions/` and are never overwritten. Imported files are registered in
place; before a later commit replaces one, its bytes move to `versions/` first, so no version is lost.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path, PurePosixPath

import yaml

from .db import DB, dumps, new_id, now
from .storage import BlobStore, guess_mime

CONTENT_SUFFIXES = {".yaml", ".yml", ".json"}


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_content(obj) -> str:
    return sha256_bytes(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode())


def parse_content(key: str, data: bytes):
    return json.loads(data) if key.endswith(".json") else yaml.safe_load(data)


def render_content(key: str, obj) -> bytes:
    if key.endswith(".json"):
        return (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode()
    return yaml.safe_dump(obj, sort_keys=False, allow_unicode=True, width=100).encode()


class StoreError(RuntimeError):
    pass


class ArtifactStore:
    def __init__(self, db: DB, blobs: BlobStore):
        self.db = db
        self.blobs = blobs

    def _version_key(self, artifact: dict, n: int, suffix: str) -> str:
        if artifact["working_key"]:
            w = PurePosixPath(artifact["working_key"])
            return (w.parent / "versions" / f"{w.stem}.v{n:03d}{w.suffix or suffix}").as_posix()
        return f".storyforge/blobs/{artifact['logical_key']}.v{n:03d}{suffix}"

    # ---------------------------------------------------------------- projects / artifacts
    def ensure_project(self, kind: str, slug: str, title: str, series_id=None, settings=None) -> str:
        p = self.db.one("SELECT id FROM projects WHERE slug=?", slug)
        if p:
            return p["id"]
        pid = new_id("prj")
        with self.db.tx():
            self.db.exec("INSERT INTO projects(id, kind, slug, title, series_id, settings_json, created_at) "
                         "VALUES (?,?,?,?,?,?,?)", pid, kind, slug, title, series_id, dumps(settings or {}), now())
            self.db.event("PROJECT_CREATED", pid, pid, slug=slug, kind=kind)
        return pid

    def project(self, slug_or_id: str) -> dict | None:
        return self.db.one("SELECT * FROM projects WHERE slug=? OR id=?", slug_or_id, slug_or_id)

    def ensure_artifact(self, project_id: str, type_: str, logical_key: str, working_key: str | None = None) -> dict:
        a = self.artifact(logical_key)
        if a:
            return a
        self.db.exec("INSERT INTO artifacts(id, project_id, type, logical_key, working_key, created_at) "
                     "VALUES (?,?,?,?,?,?)", new_id("art"), project_id, type_, logical_key, working_key, now())
        return self.artifact(logical_key)

    def artifact(self, key_or_id: str) -> dict | None:
        return self.db.one("SELECT * FROM artifacts WHERE logical_key=? OR id=?", key_or_id, key_or_id)

    def version(self, version_id: str) -> dict | None:
        v = self.db.one("SELECT * FROM artifact_versions WHERE id=?", version_id)
        if v:
            v["content"] = json.loads(v["content_json"]) if v["content_json"] is not None else None
        return v

    def current(self, key_or_id: str) -> dict | None:
        a = self.artifact(key_or_id)
        return self.version(a["current_version_id"]) if a and a["current_version_id"] else None

    def versions(self, key_or_id: str) -> list[dict]:
        a = self.artifact(key_or_id)
        if not a:
            return []
        return self.db.all("SELECT id, version, status, blob_key, mime, size_bytes, content_hash, agent_id, model_id,"
                           " prompt_version, cost_usd, created_at FROM artifact_versions WHERE artifact_id=?"
                           " ORDER BY version", a["id"])

    # ---------------------------------------------------------------- versions
    def add_version(self, artifact_id: str, *, file: Path | None = None, data: bytes | None = None,
                    content=None, inputs=(), status: str = "proposed", in_place_key: str | None = None,
                    agent_id=None, execution_id=None, provider=None, model_id=None, prompt_version=None,
                    prompt_hash=None, params=None, usage=None, cost_usd: float = 0.0, suffix: str = "") -> dict:
        """Create an immutable version from a local file, raw bytes, an existing blob (in_place_key)
        and/or JSON content. `inputs` are version ids or (version_id, role) pairs."""
        if file is None and data is None and in_place_key is None and content is None:
            raise StoreError("a version needs bytes or content")
        a = self.artifact(artifact_id)
        with self.db.tx():
            n = (self.db.scalar("SELECT MAX(version) FROM artifact_versions WHERE artifact_id=?", a["id"]) or 0) + 1
            blob_key, h, size = None, None, None
            if in_place_key is not None:
                blob_key = in_place_key
            elif file is not None or data is not None:
                blob_key = self._version_key(a, n, Path(file).suffix if file is not None else suffix)
                if file is not None:
                    self.blobs.put_file(blob_key, Path(file))
                else:
                    self.blobs.write(blob_key, data)
            if blob_key is not None:
                h, size = self.blobs.sha256(blob_key), self.blobs.size(blob_key)
            if content is not None:
                ch = sha256_content(content)
                h = ch if h is None else sha256_bytes(f"{h}:{ch}".encode())
            vid = new_id("ver")
            self.db.exec(
                "INSERT INTO artifact_versions(id, artifact_id, version, status, blob_key, mime, size_bytes, content_json,"
                " content_hash, agent_id, execution_id, provider, model_id, prompt_version, prompt_hash, params_json,"
                " usage_json, cost_usd, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                vid, a["id"], n, status, blob_key, guess_mime(blob_key) if blob_key else "application/json", size,
                None if content is None else dumps(content), h, agent_id, execution_id, provider, model_id,
                prompt_version, prompt_hash, dumps(params or {}), dumps(usage or {}), cost_usd, now())
            for inp in inputs:
                pid, role = (inp, "input") if isinstance(inp, str) else inp
                if not self.db.one("SELECT 1 AS x FROM version_inputs WHERE child_version_id=? AND parent_version_id=?",
                                   vid, pid):
                    self.db.exec("INSERT INTO version_inputs(child_version_id, parent_version_id, role) VALUES (?,?,?)",
                                 vid, pid, role)
            if status == "committed":
                self.db.exec("UPDATE artifacts SET current_version_id=? WHERE id=?", vid, a["id"])
            self.db.event("ARTIFACT_PROPOSED" if status == "proposed" else "ARTIFACT_COMMITTED", a["project_id"],
                          a["id"], version=n, version_id=vid, hash=h)
        return self.version(vid)

    def inputs_of(self, version_id: str) -> list[dict]:
        return self.db.all("SELECT v.id, v.version, v.artifact_id, v.content_hash, i.role, a.logical_key "
                           "FROM version_inputs i JOIN artifact_versions v ON v.id=i.parent_version_id "
                           "JOIN artifacts a ON a.id=v.artifact_id WHERE i.child_version_id=?", version_id)

    def children_of(self, version_id: str) -> list[dict]:
        return self.db.all("SELECT v.id, v.artifact_id FROM version_inputs i "
                           "JOIN artifact_versions v ON v.id=i.child_version_id WHERE i.parent_version_id=?", version_id)

    def read_bytes(self, version_id: str) -> bytes:
        v = self.version(version_id)
        if not v["blob_key"]:
            raise StoreError("version has no file")
        return self.blobs.read(v["blob_key"])

    def verify(self, version_id: str) -> bool:
        """True if the stored bytes/content still match the recorded hash."""
        v = self.version(version_id)
        h = None
        if v["blob_key"]:
            if not self.blobs.exists(v["blob_key"]):
                return False
            h = self.blobs.sha256(v["blob_key"])
        if v["content"] is not None:
            ch = sha256_content(v["content"])
            h = ch if h is None else sha256_bytes(f"{h}:{ch}".encode())
        return h == v["content_hash"]

    def working_drift(self, key_or_id: str) -> bool:
        """True if the working file was changed outside StoryForge (e.g. by the legacy Studio)."""
        a = self.artifact(key_or_id)
        cur = self.current(a["id"]) if a else None
        if not cur or not a["working_key"] or not self.blobs.exists(a["working_key"]):
            return False
        if cur["blob_key"]:
            want = cur["content_hash"] if cur["content"] is None else self.blobs.sha256(cur["blob_key"])
            return self.blobs.sha256(a["working_key"]) != want
        return sha256_content(parse_content(a["working_key"], self.blobs.read(a["working_key"]))) != cur["content_hash"]

    def publish(self, version_id: str):
        """Make the working key hold this version (on commit). Never destroys another version's bytes."""
        v = self.version(version_id)
        a = self.artifact(v["artifact_id"])
        wk = a["working_key"]
        if not wk or v["blob_key"] == wk:
            return
        for old in self.db.all("SELECT id, version FROM artifact_versions WHERE artifact_id=? AND blob_key=? AND id<>?",
                               a["id"], wk, version_id):
            dest = self._version_key(a, old["version"], PurePosixPath(wk).suffix)
            if self.blobs.exists(wk) and not self.blobs.exists(dest):
                self.blobs.move(wk, dest)
            self.db.exec("UPDATE artifact_versions SET blob_key=? WHERE id=?", dest, old["id"])
        if v["blob_key"]:
            self.blobs.copy(v["blob_key"], wk, overwrite=True)
        elif v["content"] is not None and PurePosixPath(wk).suffix in CONTENT_SUFFIXES:
            self.blobs.write(wk, render_content(wk, v["content"]), overwrite=True)
