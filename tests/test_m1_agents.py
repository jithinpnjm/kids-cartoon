"""M1: agent registry, versioned prompts, contracts, model registry (mock provider only)."""
import json

import pytest

from storyforge import keys as K
from storyforge.agents.catalog import AGENTS
from storyforge.contracts import AgentResult, QAFinding, QAReport, validate_content
from storyforge.prompts import load
from storyforge.registry import ModelError

from helpers import approve, run, run_ok

EXPECTED = {"creative_director", "story_architect", "story_qa", "character_designer", "environment_designer",
            "storyboard_director", "visual_artist", "animation_director", "voice_director", "sound_designer",
            "continuity_supervisor", "executive_editor", "renderer", "final_qa"}


def test_twelve_agents_with_versioned_prompts(studio):
    assert set(AGENTS) == EXPECTED
    for aid in AGENTS:
        p = load(aid)
        assert p.version == f"{aid}@v1" and len(p.sha256) == 64
        for section in ("IDENTITY", "MISSION", "SCOPE", "INPUT CONTRACT", "OUTPUT CONTRACT", "COMMIT POLICY",
                        "FAILURE POLICY"):
            assert section in p.text, (aid, section)
        info = studio.agent_info(aid)
        assert info["model_id"].startswith(("mock-", "local-")) and info["input_schema"]["type"] == "object"


def test_model_registry_selection_and_validation(studio):
    assert "gemini-omni-flash-preview" in studio.agent_info("animation_director")["compatible_models"]
    assert "gemini-nano-banana-3" not in studio.agent_info("animation_director")["compatible_models"]
    with pytest.raises(ModelError, match="lacks capability"):
        studio.set_agent_model("animation_director", "gemini-nano-banana-3")
    r = studio.models.discover("google", ["gemini-3.8-flash", "gemini-nano-banana-3", "something-new"])
    assert "gemini-omni-flash-preview" in r["missing"] and r["unprofiled"] == ["something-new"]
    with pytest.raises(ModelError, match="not available"):
        studio.set_agent_model("animation_director", "gemini-omni-flash-preview")
    assert studio.models.price("gemini-omni-flash-preview", "video", 5, {"resolution": "720p"}) == pytest.approx(0.35)
    assert studio.models.price("gemini-3.8-flash-tts", "tts", 1) == pytest.approx(3 * 0.000225)
    assert studio.models.price("mock-video", "video", 5) == 0


def test_contracts_reject_bad_content():
    assert validate_content("creative_brief", {"title": "x"})
    assert validate_content("episode_script", {"id": "e", "title": "t", "scenes": [{"id": "sc1", "shots": []}]})
    assert validate_content("character_spec", {"id": "bobo", "name": "Bobo", "desc": "a small panda cub"}) is None
    assert AgentResult.model_validate({"status": "BLOCKED", "summary": "x", "missing": ["a"]}).status == "BLOCKED"


def test_critical_finding_forces_reject():
    f = QAFinding(finding_id="1", scope="shot", target_id="s1", severity="critical", category="safety",
                  description="unsafe", blocks_release=True)
    rep = QAReport(scope="final_video", target_id="ep", scores={k: 10 for k in ("story_fidelity",)}, findings=[f],
                   decision="PASS")
    assert rep.enforced_decision() == "REJECT"


def test_full_mock_pipeline_brief_to_timeline(imported):
    s = imported
    ep = "ep01"
    run_ok(s, "creative_director", {"episode": ep, "title": "Apple Day", "idea": "Bobo and Max share one apple.",
                                    "target_seconds": 20, "characters": ["bobo", "max"], "locations": ["garden"]})
    brief = s.store.current(K.brief(ep)[0])["content"]
    assert brief["characters"] == ["bobo", "max"] and (s.settings.root / "episodes/ep01/brief.yaml").exists()
    run_ok(s, "story_architect", {"episode": ep})
    script = s.store.current(K.script(ep)[0])["content"]
    shots = [sh["id"] for sc in script["scenes"] for sh in sc["shots"]]
    assert len(shots) >= 2
    run_ok(s, "story_qa", {"episode": ep})
    assert s.store.current(K.story_qa(ep)[0])["content"]["decision"] in ("PASS", "CONDITIONAL")
    run_ok(s, "storyboard_director", {"episode": ep})
    for sh in shots:
        run_ok(s, "visual_artist", {"episode": ep, "shot": sh})
        run_ok(s, "animation_director", {"episode": ep, "shot": sh})
        run_ok(s, "voice_director", {"episode": ep, "shot": sh, "line": 0})
    run_ok(s, "sound_designer", {"episode": ep, "cue": "m1"})
    run_ok(s, "continuity_supervisor", {"episode": ep})
    run_ok(s, "executive_editor", {"episode": ep})
    tl = s.store.current(K.timeline(ep)[0])["content"]
    assert [c["shot_id"] for c in tl["clips"]] == shots and all(c["video"] for c in tl["clips"])
    assert any(a["track"] == "music" for a in tl["audio"])
    # every generated version records agent, model, prompt hash and lineage
    kf = s.store.current(K.keyframe(ep, shots[0])[0])
    assert kf["agent_id"] == "visual_artist" and kf["model_id"] == "mock-image" and len(kf["prompt_hash"]) == 64
    assert {i["logical_key"] for i in s.store.inputs_of(kf["id"])} >= {K.storyboard(ep)[0], K.style()[0]}
    assert (s.settings.root / f"episodes/{ep}/keyframes/{shots[0]}.png").read_bytes()[:4] == b"\x89PNG"
    # local FFmpeg render of the approved timeline, then the validator watches it
    import shutil
    if shutil.which("ffmpeg"):
        from storyforge.render import probe
        run_ok(s, "renderer", {"episode": ep, "preview": True})
        final = s.settings.root / f"episodes/{ep}/final/{ep}.mp4"
        assert final.exists() and probe(final) > 0.5
        assert (s.settings.root / f"episodes/{ep}/final/{ep}.srt").read_text().startswith("1\n")
        run_ok(s, "final_qa", {"episode": ep})
        assert s.store.current(K.final_qa(ep)[0])["content"]["decision"] == "PASS"


def test_revision_changes_only_the_requested_shot(imported):
    s = imported
    run_ok(s, "creative_director", {"episode": "ep02", "title": "Rain", "idea": "Max learns to share an umbrella.",
                                    "target_seconds": 20, "characters": ["max", "bobo"], "locations": ["garden"]})
    run_ok(s, "story_architect", {"episode": "ep02"})
    j, p = run(s, "story_architect", {"episode": "ep02", "instruction": "In sc1_sh2 Max jumps in a puddle"})
    changed = p["result"]["change_summary"]["changed_fields"]
    assert changed == ["scenes[sc1].shots[sc1_sh2].action"]
    assert "scenes[sc1]" not in p["result"]["change_summary"]["preserved_fields"]
    # a committed revision is built from its own previous version: that must not make it stale
    from helpers import approve
    approve(s, p)
    assert not s.store.artifact(K.script("ep02")[0])["stale"]
    j2, _ = run(s, "story_qa", {"episode": "ep02"})
    assert j2["status"] == "succeeded", j2["error"]


def test_locked_character_cannot_change_silently(imported):
    j, p = run(imported, "character_designer", {"character": "bobo", "mode": "spec", "spec": {"desc": "a tall giraffe now"}})
    assert j["status"] == "blocked" and "locked" in j["error"]["reason"]
    j, p = run(imported, "character_designer", {"character": "bobo", "mode": "spec", "spec": {"voice": {"tts": "Kore"}}})
    assert j["status"] == "succeeded" and p["status"] == "open"


def test_missing_inputs_block_with_exact_dependency(imported):
    j, _ = run(imported, "storyboard_director", {"episode": "nope"})
    assert j["status"] == "blocked" and "episode.nope.script" in j["error"]["missing"]


def test_invalid_agent_output_cannot_be_committed(imported):
    s = imported
    a = s.store.ensure_artifact(s.project_for({"episode": "ep03"}), "creative_brief", "episode.ep03.brief")
    v = s.store.add_version(a["id"], content={"title": ""})  # violates the creative_brief contract
    bad = s.proposals.create(a["project_id"], AgentResult(status="PROPOSED", summary="bad"), [v["id"]])
    assert bad["status"] == "invalid" and bad["impact"]["invalid"][0]["artifact"] == "episode.ep03.brief"
    with pytest.raises(Exception, match="invalid"):
        approve(s, bad)


def test_real_provider_never_falls_back_to_mock_models(tmp_path):
    from storyforge.studio import Studio
    s = Studio(root=tmp_path, default_provider="google")
    picked = {a: s.agent_model(a) for a in s.agents}
    assert all(m["provider"] in ("google", "local") for m in picked.values()), picked
    assert picked["renderer"]["provider"] == "local" and picked["final_qa"]["model_id"] == "gemini-4-neon"
    assert picked["animation_director"]["model_id"] == "gemini-omni-flash-preview"  # preview allowed
    assert picked["story_qa"]["model_id"] == "gemini-4-neon"  # validator preference
