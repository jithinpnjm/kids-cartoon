"""Runtime API: token auth, no secret leakage, signed media, job + approval round trip."""
import json

import pytest
from fastapi.testclient import TestClient

from storyforge.runtime import create_app
from storyforge.worker import Worker

TOKEN = "test-token"


@pytest.fixture
def client(imported, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyTESTKEY000000000000000000000")
    return TestClient(create_app(imported, token=TOKEN)), imported


H = {"Authorization": f"Bearer {TOKEN}"}


def test_health_is_open_everything_else_needs_token(client):
    c, _ = client
    assert c.get("/api/health").json()["ok"]
    assert c.get("/api/status").status_code == 401
    assert c.get("/api/status", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert c.get("/api/status", headers=H).status_code == 200


def test_api_key_never_leaks(client):
    c, _ = client
    blob = json.dumps([c.get("/api" + p, headers=H).json() for p in ("/status", "/agents", "/models", "/budget", "/events")])
    assert "AIzaSyTESTKEY" not in blob
    assert c.get("/api/status", headers=H).json()["api_key_source"] == "env"


def test_signed_media_only(client):
    c, s = client
    a = c.get("/api/artifacts/character.bobo.sheet", headers=H).json()
    u = a["current"]["url"]
    assert u.startswith("/api/media/characters/bobo/sheet_v1.png?exp=")
    r = c.get(u)
    assert r.status_code == 200 and r.headers["content-type"] == "image/png" and r.content[:4] == b"\x89PNG"
    assert c.get(u.replace("sig=", "sig=0")).status_code == 403
    assert c.get("/api/media/.env?exp=9999999999&sig=x").status_code == 403


def test_job_and_approval_round_trip(client):
    c, s = client
    est = c.post("/api/estimate", headers=H, json={"agent_id": "story_qa", "payload": {"episode": "ep00"}}).json()
    assert est["estimated_cost_usd"] == 0 and est["provider"] == "mock"
    j = c.post("/api/jobs", headers=H, json={"agent_id": "story_qa", "payload": {"episode": "ep00"}}).json()
    assert j["status"] == "queued"
    Worker(s).run_until_idle(20)
    j = c.get(f"/api/jobs/{j['id']}", headers=H).json()
    assert j["status"] == "succeeded"
    p = c.get(f"/api/proposals/{j['proposal_id']}", headers=H).json()
    assert p["versions"][0]["content"]["decision"] in ("PASS", "CONDITIONAL")
    bad = c.post(f"/api/proposals/{p['id']}/approve", headers=H, json={"hashes": ["x"]})
    assert bad.status_code == 409
    ok = c.post(f"/api/proposals/{p['id']}/approve", headers=H,
                json={"hashes": [v["content_hash"] for v in p["versions"]], "reviewer": "Jithin"})
    assert ok.status_code == 200 and ok.json()["status"] == "committed"
    assert c.get("/api/artifacts/episode.ep00.qa.story", headers=H).json()["current"]["status"] == "committed"


def test_incompatible_model_choice_is_refused(client):
    c, _ = client
    r = c.put("/api/agents/voice_director/model", headers=H, json={"model_id": "gemini-nano-banana-3"})
    assert r.status_code == 422 and "lacks capability" in r.json()["detail"]


def test_openapi_is_typed(client):
    c, _ = client
    spec = c.get("/openapi.json").json()
    assert {"/api/jobs", "/api/proposals/{pid}/approve", "/api/agents/{agent_id}/model"} <= set(spec["paths"])
    assert "JobOut" in spec["components"]["schemas"]


def test_estimate_points_to_next_step(client):
    c, _ = client
    r = c.post("/api/estimate", headers=H, json={"agent_id": "renderer", "payload": {"episode": "ep00"}})
    assert r.status_code == 409 and r.json()["detail"].startswith("Next step: Edit")
    pr = c.get("/api/projects/ep00/progress", headers=H).json()
    assert pr["next"] and {x["id"] for x in pr["steps"]} >= {"script", "keyframes", "timeline", "final"}
