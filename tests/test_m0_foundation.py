"""M0: schema, immutable store, import, secrets, budgets."""
import shutil

import pytest
import yaml

from storyforge.budget import BudgetGuard
from storyforge.config import Settings
from storyforge.providers.mock import tiny_png
from storyforge.secrets import LocalSecrets, redact
from storyforge.storage import StorageError, sign, verify_signature
from storyforge.store import StoreError
from storyforge.studio import Studio


def test_migrations_are_idempotent(studio, root):
    tables = {r["name"] for r in studio.db.all("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"projects", "artifacts", "artifact_versions", "version_inputs", "proposals", "approvals", "jobs",
            "job_deps", "events", "cost_ledger", "model_profiles", "agent_settings", "alembic_version"} <= tables
    assert studio.db.scalar("SELECT version_num FROM alembic_version") == "0001"
    again = Studio(Settings(root=root, default_provider="mock"))  # second start: no-op upgrade
    assert again.db.scalar("SELECT COUNT(*) FROM agent_settings") == 12


def test_import_builds_committed_v1_with_lineage(imported):
    s = imported
    kf = s.store.current("episode.ep00.keyframes.sc1_sh1.png")
    assert kf["version"] == 1 and kf["status"] == "committed" and kf["blob_key"] == "episodes/ep00/keyframes/sc1_sh1.png"
    parents = {i["logical_key"] for i in s.store.inputs_of(kf["id"])}
    assert parents == {"episode.ep00.script", "character.bobo.sheet", "location.garden.plate"}
    line = s.store.current("episode.ep00.audio.sc1_sh1_0_bobo.wav")
    assert {i["logical_key"] for i in s.store.inputs_of(line["id"])} == {"episode.ep00.script", "character.bobo.spec"}
    assert s.db.scalar("SELECT COUNT(*) FROM approvals WHERE reviewer='import'") == s.db.scalar("SELECT COUNT(*) FROM artifacts")
    assert all(s.store.verify(v["id"]) for v in s.db.all("SELECT id FROM artifact_versions"))
    assert s.import_repo()["created"] == []  # idempotent


def test_versions_are_immutable_and_publish_keeps_history(imported, root):
    s = imported
    a = s.store.artifact("character.bobo.sheet")
    v1 = s.store.current(a["id"])
    v2 = s.store.add_version(a["id"], data=tiny_png("bobo-v2"), suffix=".png", agent_id="test")
    assert v2["blob_key"] == "characters/bobo/versions/sheet_v1.v002.png" and v2["status"] == "proposed"
    with pytest.raises(StorageError):
        s.blobs.write(v2["blob_key"], b"overwrite")
    s.store.publish(v2["id"])
    assert (root / "characters/bobo/sheet_v1.png").read_bytes() == tiny_png("bobo-v2")
    moved = s.store.version(v1["id"])
    assert moved["blob_key"] == "characters/bobo/versions/sheet_v1.v001.png" and s.store.verify(v1["id"])
    with pytest.raises(StoreError):
        s.store.add_version(a["id"])


def test_storage_keys_cannot_escape_root(studio):
    for bad in ("../x", "/etc/passwd", "a/../../b"):
        with pytest.raises(StorageError):
            studio.blobs.exists(bad)


def test_signed_media_urls():
    exp, sig = sign(b"k", "characters/bobo/sheet_v1.png", 60, now=1000)
    assert verify_signature(b"k", "characters/bobo/sheet_v1.png", exp, sig, now=1001)
    assert not verify_signature(b"k", "characters/max/sheet_v1.png", exp, sig, now=1001)
    assert not verify_signature(b"k", "characters/bobo/sheet_v1.png", exp, sig, now=exp + 1)


def test_sync_turns_outside_edits_into_proposals(imported, root):
    s = imported
    # legacy Studio regenerates a keyframe: backs up the old take, overwrites the working file
    kf = root / "episodes/ep00/keyframes/sc1_sh1.png"
    (kf.parent / "takes").mkdir()
    shutil.copy2(kf, kf.parent / "takes/sc1_sh1_20261212-120000.png")
    kf.write_bytes(tiny_png("regenerated"))
    # and edits the script yaml
    ep = yaml.safe_load((root / "episodes/ep00/episode.yaml").read_text())
    ep["title"] = "Where is my red bandana?"
    (root / "episodes/ep00/episode.yaml").write_text(yaml.safe_dump(ep))
    props = s.sync()
    assert {p["versions"][0]["logical_key"] for p in props} == {"episode.ep00.keyframes.sc1_sh1.png", "episode.ep00.script"}
    assert kf.read_bytes() == tiny_png("k1")  # committed take restored from takes/
    cur = s.store.current("episode.ep00.keyframes.sc1_sh1.png")
    assert s.store.verify(cur["id"]) and cur["blob_key"].endswith("versions/sc1_sh1.v001.png")
    assert s.sync() == []  # nothing new


def test_secrets_fallback_chain_and_redaction(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    sec = LocalSecrets(tmp_path, use_keyring=False)
    assert sec.get("GEMINI_API_KEY") is None
    (tmp_path / ".env").write_text("GEMINI_API_KEY='from-dotenv'\n")
    assert sec.get("GEMINI_API_KEY") == "from-dotenv" and sec.source("GEMINI_API_KEY") == ".env"
    monkeypatch.setenv("GEMINI_API_KEY", "from-env")
    assert sec.get("GEMINI_API_KEY") == "from-env" and sec.source("GEMINI_API_KEY") == "env"
    assert "AIza" not in redact("bad key AIzaSyA1234567890abcdefghijklmnop in url")
    assert "s3cret" not in redact("call failed key=s3cret", "s3cret")


def test_budget_caps(studio, root):
    (root / "ledger.csv").write_text("time,kind,model,units,usd,asset\n"
                                     "2026-12-01T10:00:00,video,x,8,9.5,episodes/ep00/clips/a.mp4\n"
                                     "2026-11-01T10:00:00,video,x,8,100,episodes/ep00/clips/b.mp4\n")
    b = BudgetGuard(studio.db, root / "ledger.csv", job_cap=2.0, episode_cap=10.0, month_cap=10.0)
    assert b.month_spent("2026-12") == 9.5 and b.episode_spent("ep00") == 109.5
    assert not b.check(2.5).ok and "per-job" in b.check(2.5).reason
    assert not b.check(1.0, "ep00").ok
