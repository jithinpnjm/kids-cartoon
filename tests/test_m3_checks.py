"""M3: inline tiered checks (once per new item), validator timeouts, step-order gating."""
from storyforge.providers.base import ProviderError, Usage
from storyforge.providers.mock import MockProvider

from helpers import approve, run, run_ok

EP = "ep00"


def test_keyframe_and_clip_are_checked_once_inline(imported):
    s = imported
    mock = MockProvider()
    s.set_provider("mock", mock)
    run_ok(s, "storyboard_director", {"episode": EP})
    j, p = run(s, "visual_artist", {"episode": EP, "shot": "sc1_sh1"})
    checks = p["result"]["checks"]
    assert j["status"] == "succeeded" and len(checks) == 1 and checks[0]["checked_by"] == "mock-llm"
    assert "passed" in p["summary"]
    approve(s, p)
    j, p = run(s, "animation_director", {"episode": EP, "shot": "sc1_sh1"})
    assert j["status"] == "succeeded" and len(p["result"]["checks"]) == 1
    assert [op for op, _ in mock.calls].count("review") == 2  # one quick check per item, no whole-set re-check


def test_serious_finding_escalates_to_strong_checker(imported):
    s = imported
    run_ok(s, "storyboard_director", {"episode": EP})

    class Picky(MockProvider):
        def review(self, model, prompt, media, *, mock=None, timeout=None):
            self._enter("review", model)
            n = sum(1 for op, _ in self.calls if op == "review")
            sev = "major" if n == 1 else "minor"
            return {"findings": [{"severity": sev, "description": f"pass {n}"}]}, Usage("qa", 1, 0.0, model)
    picky = Picky()
    s.set_provider("mock", picky)
    j, p = run(s, "visual_artist", {"episode": EP, "shot": "sc1_sh1"})
    c = p["result"]["checks"][0]
    assert c["escalated"] and c["findings"][0]["description"] == "pass 2"
    assert any("pass 2" in w for w in p["result"]["warnings"])


def test_checker_timeout_does_not_hang_the_job(imported):
    s = imported
    run_ok(s, "storyboard_director", {"episode": EP})
    s.set_provider("mock", MockProvider(fail_plan={"review": ["transient", "transient"]}))
    j, p = run(s, "visual_artist", {"episode": EP, "shot": "sc1_sh1"})
    assert j["status"] == "succeeded"
    assert p["result"]["checks"][0]["check_failed"].startswith("check failed - review manually")
    assert "review manually" in p["summary"]


def test_steps_run_in_order(imported):
    s = imported
    assert s.preflight("visual_artist", {"episode": EP, "shot": "sc1_sh1"}).startswith("Next step: Storyboard")
    assert s.preflight("executive_editor", {"episode": EP}) is None  # imported keyframes for every shot
    assert s.preflight("renderer", {"episode": EP}).startswith("Next step: Edit")
    assert s.preflight("voice_director", {"episode": EP, "shot": "sc1_sh1", "line": 0}) is None
    run_ok(s, "storyboard_director", {"episode": EP})
    assert s.preflight("visual_artist", {"episode": EP, "shot": "sc1_sh1"}) is None
    s.set_provider("mock", MockProvider())
    run(s, "character_designer", {"character": "bobo"})  # unapproved: nothing changes
    assert s.progress(EP)["next"]["id"] == "clips"  # imported: script without a brief still counts the brief done


def test_editor_blocked_without_keyframes(studio):
    s = studio
    s.import_repo()
    for sh in ("sc1_sh1", "sc1_sh2"):
        s.db.exec("UPDATE artifacts SET stale=1 WHERE logical_key=?", f"episode.{EP}.keyframes.{sh}.png")
    assert s.preflight("executive_editor", {"episode": EP}) == "Next step: Keyframes - approve it before this step"


def test_paid_video_download_is_retried_for_free(tmp_path):
    from types import SimpleNamespace as NS

    import pytest

    from storyforge.providers.gemini import GeminiProvider

    class Files:
        def __init__(self):
            self.fail = True

        def get(self, name):
            return NS(state=NS(name="ACTIVE"))

        def download(self, file, destination=None):
            if self.fail:
                raise TypeError("unexpected keyword argument 'destination'")
            return b"MP4DATA"

    calls = []

    class Interactions:
        def create(self, **kw):
            calls.append(kw)
            return NS(id="r1", usage=None, output_video=NS(data=None, uri="https://x/files/abc123:download"))

    files = Files()
    g = GeminiProvider("k", lambda *a, **k: 0.35, client=NS(files=files, interactions=Interactions()),
                       state_dir=tmp_path)
    with pytest.raises(ProviderError) as e:
        g.generate_video("veo", "p", [], seconds=5)
    assert e.value.usage.cost_usd == 0.35 and e.value.provider_request_id.endswith("abc123:download")
    files.fail = False
    media, u = g.generate_video("veo", "p", [], seconds=5)
    assert media.data == b"MP4DATA" and u.cost_usd == 0.0 and len(calls) == 1  # no second paid generation
