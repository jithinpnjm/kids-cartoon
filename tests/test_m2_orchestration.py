"""M2: persistent DAG queue, leases, retries, recovery, concurrency limits, budget gates,
proposal -> commit lifecycle and dependency invalidation."""
import threading
import time

import pytest

from storyforge import keys as K
from storyforge.providers.mock import MockProvider, tiny_png
from storyforge.queue import QueueError, _at
from storyforge.worker import Worker

from helpers import approve, run, run_ok

EP = "ep00"


def drain(s, n=4):
    Worker(s, concurrency=n).run_until_idle(30)


def board(s):
    run_ok(s, "storyboard_director", {"episode": EP})


# ---------------------------------------------------------------- invalidation
def test_commit_marks_only_descendants_stale(imported):
    s = imported
    bobo_kf, max_kf = K.keyframe(EP, "sc1_sh1")[0], K.keyframe(EP, "sc1_sh2")[0]
    line = "episode.ep00.audio.sc1_sh1_0_bobo.wav"
    # new Bobo sheet proposed: impact shows exactly the dependent artifacts
    j, p = run(s, "character_designer", {"character": "bobo"})
    assert p["impact"]["stale_nodes"] == [bobo_kf]
    approve(s, p)
    st = {a["logical_key"]: a["stale"] for a in s.db.all("SELECT logical_key, stale FROM artifacts")}
    assert st[bobo_kf] == 1 and st[max_kf] == 0 and st[line] == 0 and st["character.max.sheet"] == 0
    assert "character.bobo.sheet changed" in s.store.artifact(bobo_kf)["stale_reason"]
    # a stale input blocks downstream work with the exact reason
    j, _ = run(s, "animation_director", {"episode": EP, "shot": "sc1_sh1"})
    assert j["status"] == "blocked" and any(bobo_kf in m for m in j["error"]["missing"])
    # regenerate the keyframe from the new sheet -> fresh again
    board(s)
    run_ok(s, "visual_artist", {"episode": EP, "shot": "sc1_sh1"})
    assert s.store.artifact(bobo_kf)["stale"] == 0


def test_staleness_flows_down_chains(imported):
    s = imported
    board(s)
    run_ok(s, "visual_artist", {"episode": EP, "shot": "sc1_sh2"})
    run_ok(s, "animation_director", {"episode": EP, "shot": "sc1_sh2"})
    clip = K.clip(EP, "sc1_sh2")[0]
    j, p = run(s, "character_designer", {"character": "max"})
    assert set(p["impact"]["stale_nodes"]) == {K.keyframe(EP, "sc1_sh2")[0], clip}
    approve(s, p)
    assert s.store.artifact(clip)["stale"] == 1  # via its keyframe and directly via the sheet



def test_pure_chain_a_b_c(studio):
    from storyforge.contracts import AgentResult
    s = studio
    pid = s.project_for({})
    v = {}
    for name, parent in (("a", None), ("b", "a"), ("c", "b")):
        art = s.store.ensure_artifact(pid, "note", f"t.{name}")
        v[name] = s.store.add_version(art["id"], content={"n": name}, status="committed",
                                      inputs=[v[parent]["id"]] if parent else [])
    s.store.ensure_artifact(pid, "note", "t.unrelated")
    new_a = s.store.add_version(s.store.artifact("t.a")["id"], content={"n": "a2"})
    prop = s.proposals.create(pid, AgentResult(status="PROPOSED", summary="a2"), [new_a["id"]])
    assert prop["impact"]["stale_nodes"] == ["t.b", "t.c"]
    approve(s, prop)
    assert s.store.artifact("t.b")["stale_reason"].startswith("t.a changed")
    assert s.store.artifact("t.c")["stale_reason"] == "t.b is stale"
    assert s.store.artifact("t.unrelated")["stale"] == 0


def test_approval_must_name_exact_hash_and_reject_works(imported):
    s = imported
    j, p = run(s, "character_designer", {"character": "max"})
    with pytest.raises(Exception, match="do not match"):
        s.approve(p["id"], ["0" * 64], "Jithin")
    r = s.reject(p["id"], "Jithin", "too dark")
    assert r["status"] == "rejected" and r["versions"][0]["status"] == "rejected"
    assert s.store.current("character.max.sheet")["version"] == 1
    with pytest.raises(Exception, match="rejected"):
        approve(s, p)
    revs = s.db.scalar("SELECT current_revision FROM projects WHERE slug='sunny-pets'")
    assert revs == 0


def test_tampered_version_cannot_be_committed(imported, root):
    s = imported
    j, p = run(s, "character_designer", {"character": "max"})
    (root / p["versions"][0]["blob_key"]).write_bytes(b"tampered")
    with pytest.raises(Exception, match="changed in storage"):
        approve(s, p)


# ---------------------------------------------------------------- queue semantics
def test_idempotent_submission(imported):
    s = imported
    a = s.submit("story_qa", {"episode": EP})
    b = s.submit("story_qa", {"episode": EP})
    assert a["id"] == b["id"]
    c = s.submit("story_qa", {"episode": EP}, rerun=True)
    assert c["id"] != a["id"]


def test_dag_waits_for_parent_commit(imported):
    s = imported
    sb = s.submit("storyboard_director", {"episode": EP})
    kf = s.submit("visual_artist", {"episode": EP, "shot": "sc1_sh2"}, depends_on=[sb["id"]])
    drain(s)
    assert s.queue.get(sb["id"])["status"] == "succeeded"
    assert s.queue.get(kf["id"])["status"] == "queued"  # parent's proposal not committed yet
    approve(s, s.proposals.get(s.queue.get(sb["id"])["proposal_id"]))
    drain(s)
    assert s.queue.get(kf["id"])["status"] == "succeeded"


def test_rejecting_parent_blocks_dependents(imported):
    s = imported
    sb = s.submit("storyboard_director", {"episode": EP})
    kf = s.submit("visual_artist", {"episode": EP, "shot": "sc1_sh1"}, depends_on=[sb["id"]])
    drain(s)
    s.reject(s.queue.get(sb["id"])["proposal_id"], "Jithin")
    assert s.queue.get(kf["id"])["status"] == "blocked"


def test_transient_errors_retry_with_backoff(imported):
    s = imported
    s.queue.base_backoff = 0.05
    s.set_provider("mock", MockProvider(fail_plan={"generate_image": ["transient", "quota"]}))
    j, p = run(s, "character_designer", {"character": "max"})
    assert j["status"] == "succeeded" and j["attempt"] == 3 and p["status"] == "open"
    assert s.db.scalar("SELECT COUNT(*) FROM events WHERE type='JOB_RETRY' AND entity_id=?", j["id"]) == 2


def test_permanent_error_fails_and_cascades(imported):
    s = imported
    s.set_provider("mock", MockProvider(fail_plan={"generate_image": ["safety"]}))
    a = s.submit("character_designer", {"character": "max"})
    b = s.submit("story_qa", {"episode": EP}, depends_on=[a["id"]])
    drain(s)
    a, b = s.queue.get(a["id"]), s.queue.get(b["id"])
    assert a["status"] == "failed" and a["attempt"] == 1 and a["error"]["kind"] == "safety"
    assert b["status"] == "blocked"


def test_recovery_after_worker_crash(imported):
    s = imported
    j = s.submit("story_qa", {"episode": EP})
    claimed = s.queue.claim("dead-worker")
    assert claimed["id"] == j["id"] and claimed["status"] == "running"
    s.db.exec("UPDATE jobs SET lease_expires_at=? WHERE id=?", _at(-1), j["id"])  # worker died, lease ran out
    out = s.queue.recover()
    assert out["requeued"] == [j["id"]]
    drain(s)
    j = s.queue.get(j["id"])
    assert j["status"] == "succeeded" and j["attempt"] == 2


def test_recovery_finishes_job_whose_output_was_persisted(imported):
    s = imported
    j = s.submit("story_qa", {"episode": EP})
    job = s.queue.claim("w1")
    s._persist_hook = None
    # simulate: worker persisted the proposal, then crashed before marking the job done
    from storyforge.agents.base import Ctx  # noqa: F401
    r = s.execute(job, "inline")  # inline execution marks succeeded; undo to emulate the crash window
    s.db.exec("UPDATE jobs SET status='running', lease_expires_at=? WHERE id=?", _at(-1), j["id"])
    assert s.queue.recover()["completed"] == [j["id"]]
    assert s.queue.get(j["id"])["proposal_id"] == r["proposal"]["id"]


def test_parallel_with_capability_limits(imported):
    s = imported
    board(s)
    s.set_provider("mock", MockProvider(delay=0.25))
    live, peak, lock = [0], [0], threading.Lock()
    prov = s.provider("mock")
    orig = prov.generate_image

    def tracked(*a, **k):
        with lock:
            live[0] += 1
            peak[0] = max(peak[0], live[0])
        try:
            return orig(*a, **k)
        finally:
            with lock:
                live[0] -= 1
    prov.generate_image = tracked
    s.settings.capability_limits["image"] = 2
    for sh in ("sc1_sh1", "sc1_sh2"):
        s.submit("visual_artist", {"episode": EP, "shot": sh})
    for c in ("bobo", "max"):
        s.submit("character_designer", {"character": c})
    t = time.time()
    drain(s, n=4)
    assert peak[0] == 2  # 4 image jobs, never more than 2 at once
    assert time.time() - t < 4 * 0.25 + 0.4  # but they did overlap


# ---------------------------------------------------------------- cost gates
def test_paid_jobs_wait_for_confirmation_and_budget(imported):
    s = imported
    s.set_agent_model("character_designer", "gemini-nano-banana-3")
    j = s.submit("character_designer", {"character": "max"})
    assert j["status"] == "awaiting_confirmation" and j["estimated_cost_usd"] == pytest.approx(0.0504)
    drain(s)
    assert s.queue.get(j["id"])["status"] == "awaiting_confirmation"  # never dispatched unconfirmed
    s.budget.job_cap = 0.01
    with pytest.raises(QueueError, match="per-job cap"):
        s.confirm(j["id"])
    s.budget.job_cap = 2.0
    s.set_provider("google", MockProvider())  # stand-in so no paid call is made in tests
    assert s.confirm(j["id"])["status"] == "queued"
    s.budget.month_cap = 0.0  # cap lowered after confirmation: dispatch re-checks and parks the job
    drain(s)
    j = s.queue.get(j["id"])
    assert j["status"] == "awaiting_confirmation" and j["error"]["kind"] == "budget"


def test_cancel_queued_job_blocks_dependents(imported):
    s = imported
    a = s.submit("story_qa", {"episode": EP})
    b = s.submit("story_qa", {"episode": EP}, depends_on=[a["id"]], rerun=True)
    s.queue.cancel(a["id"])
    assert s.queue.get(a["id"])["status"] == "cancelled" and s.queue.get(b["id"])["status"] == "blocked"


def test_events_cover_the_lifecycle(imported):
    s = imported
    run_ok(s, "story_qa", {"episode": EP})
    types = {e["type"] for e in s.events(limit=1000)}
    assert {"PROJECT_CREATED", "ARTIFACT_PROPOSED", "ARTIFACT_VALIDATED", "ARTIFACT_COMMITTED", "JOB_QUEUED",
            "JOB_STARTED", "JOB_COMPLETED"} <= types
