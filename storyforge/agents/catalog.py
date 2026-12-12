"""The specialist agents (blueprint 5). Prompts: storyforge/prompts/<id>/vN.md.

Each agent reads only committed, fresh inputs from the context and only *proposes* outputs.
Every model call has a `mock` builder so the whole pipeline runs offline with the mock provider.
Prompt wording for images/video/voice is carried over from studio/toonlib.py (proven on this account).
"""
from __future__ import annotations

import copy
import json
import re
from typing import Literal

from pydantic import BaseModel, Field

from .. import keys as K
from ..contracts import (CreativeBrief, EpisodeScript, QAFinding, QAReport, Storyboard, StoryboardShot,
                         Timeline, TimelineClip, ArtifactRef, coerce_finding)
from ..providers.base import Media
from ..providers.base import ProviderError
from .base import CHECK_TIMEOUT, Agent, Blocked, Ctx, Need

CAMERAS = ["wide", "medium", "close-up", "extreme close-up", "over-the-shoulder", "low angle", "high angle"]
MOVES = ["static", "slow push-in", "pull back", "pan left", "pan right", "tracking (follow)", "orbit", "tilt up"]


# ------------------------------------------------------------------ inline checks (one call per new item)
KEYFRAME_CHECK = (
    "Validate this newly generated cartoon keyframe (last attachment) against the model sheets. Shot: {shot} "
    "Characters that must appear: {names}. Report findings: a character drifting from its model sheet (species, "
    "colours, markings, outfit, proportions, size relative to others); a required character missing or an extra "
    "one; the picture contradicting the shot; text, letters or logos; anything unsafe for ages 2-6. Severity: "
    "critical = unsafe or unrecognisable character, major = clearly wrong look/size or missing character, minor = "
    "small details. Only report what you can see. Return JSON {{findings:[{{severity, category, description}}], "
    "uncertain: bool}}.\n")
CLIP_CHECK = (
    "Validate this newly generated animated clip (last attachment). Compare it with its starting keyframe and the "
    "model sheets. Script action: {action}. Dialogue: {dialogue}. Report findings: a character changing size, "
    "shape, colours or features; a missing or extra character; morphing, extra limbs, flicker; missing, cut-off or "
    "wrong-speaker speech, music in the clip; text on screen; anything unsafe. Severity as a parent watching a "
    "preschool cartoon would notice: critical = unsafe or unrecognisable, major = clearly wrong size/look, missing "
    "character, dialogue cut off/missing/wrong speaker, obvious morphing; minor = everything else. Do not repeat "
    "an issue. Return JSON {{findings:[{{severity, category, description}}], uncertain: bool}}.\n")


FINAL_QA_PROMPT = (
    "Review the final episode as the release reviewer for ages 2-6. Compare it with the model sheets and the shot "
    "list. Report findings (target_id = shot id, with approximate timestamp in observed): character identity drift "
    "or a wrong/missing/extra character; picture contradicting the shot's action; dialogue problems (missing, "
    "wrong speaker, mismatched with the script); visual glitches (morphing, extra limbs, text/letters/logos); "
    "pacing problems; anything unsafe or frightening. Severity: critical = safety or unusable shot, major = clearly "
    "visible to a viewer, minor = small polish. Only report what you actually see. Return JSON "
    "{scores:{story_fidelity, character_continuity, visual_quality, animation_quality, audio_quality, "
    "safety: 0-10}, findings:[{target_id, severity, category, description, observed, expected, "
    "recommended_action}], decision: PASS|CONDITIONAL|REJECT, summary}.\n\n")


def _shot_times(shots: list[dict]) -> list[tuple[float, float]]:
    out, t = [], 0.0
    for sh in shots:
        d = float(sh.get("seconds", 5))
        out.append((t, d))
        t += d
    return out


def sample_frames(video: Media | None, times: list[float]) -> list[tuple[float, Media]]:
    """One 480p JPEG per timestamp (FFmpeg). Empty when FFmpeg or the video is unusable (fall back to the video)."""
    import shutil
    import subprocess
    import tempfile
    from pathlib import Path
    if not video or not shutil.which("ffmpeg"):
        return []
    out = []
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "v.mp4"
        src.write_bytes(video.data)
        for n, ts in enumerate(times):
            dst = Path(td) / f"f{n}.jpg"
            r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(ts), "-i", str(src), "-frames:v", "1",
                                "-vf", "scale=-2:480", "-q:v", "4", str(dst)], capture_output=True, timeout=60)
            if r.returncode or not dst.exists() or not dst.stat().st_size:
                # past the end of a short (mock) video: try its first frame
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-frames:v", "1", "-vf",
                                "scale=-2:480", str(dst)], capture_output=True, timeout=60)
            if dst.exists() and dst.stat().st_size:
                out.append((ts, Media(dst.read_bytes(), ".jpg", "image/jpeg")))
    return out if len(out) == len(times) else []


def check_label(r: dict) -> str:
    if r.get("check_failed"):
        return "check failed - review manually"
    n = len(r.get("findings", []))
    who = r.get("checked_by", "validator") + (" (escalated)" if r.get("escalated") else "")
    return f"{who}: {'passed' if not n else f'{n} issue(s)'}"


# ------------------------------------------------------------------ helpers
def committed_ids(studio, type_: str) -> list[str]:
    rows = studio.db.all("SELECT logical_key FROM artifacts WHERE type=? AND current_version_id IS NOT NULL "
                         "ORDER BY logical_key", type_)
    return [r["logical_key"].split(".")[1] for r in rows]


def style_text(ctx: Ctx) -> str:
    return ((ctx.content(K.style()[0]) or {}).get("style") or "").strip()


_STYLE_DRIFT = re.compile(r"\b(3d|cgi|cg|rendered|render|photo-?real\w*|realistic|pixar|disney|dreamworks|ghibli|anime|"
                          r"unreal engine|octane|clay(mation)?|stop[- ]motion)\b", re.I)


def strip_style(prompt: str) -> tuple[str, list[str]]:
    """Keyframe prompts describe content only; the style bible is the single source of the look.
    Drops sentences that name another rendering style or a studio (style drift / copying)."""
    keep, dropped = [], []
    for sent in re.split(r"(?<=[.!?])\s+", prompt.strip()):
        (dropped if _STYLE_DRIFT.search(sent) or re.search(r"\bstyle\b", sent, re.I) else keep).append(sent)
    return " ".join(keep), dropped


def script_of(ctx: Ctx, ep: str) -> dict:
    s = ctx.content(K.script(ep)[0])
    if not s:
        raise Blocked("the episode script is not committed", [K.script(ep)[0]])
    return s


def find_shot(script: dict, shot_id: str):
    for sc in script.get("scenes", []):
        for sh in sc.get("shots", []):
            if sh["id"] == shot_id:
                return sc, sh
    raise Blocked(f"shot {shot_id} is not in the committed script", [shot_id])


def script_needs(studio, ep) -> list[Need]:
    return [Need(key=K.script(ep)[0])]


def committed_script(studio, ep) -> dict:
    v = studio.store.current(K.script(ep)[0])
    return (v or {}).get("content") or {}


def diff_fields(old, new, prefix="") -> list[str]:
    """Shot-level diff so a revision reports exactly what it changed."""
    out = []
    if isinstance(old, dict) and isinstance(new, dict):
        for k in sorted(set(old) | set(new)):
            if old.get(k) != new.get(k):
                out += diff_fields(old.get(k), new.get(k), f"{prefix}.{k}" if prefix else k)
        return out
    if isinstance(old, list) and isinstance(new, list) and all(isinstance(x, dict) and "id" in x for x in old + new):
        o, n = {x["id"]: x for x in old}, {x["id"]: x for x in new}
        for i in sorted(set(o) | set(n)):
            if o.get(i) != n.get(i):
                out += diff_fields(o.get(i), n.get(i), f"{prefix}[{i}]")
        return out
    return [prefix] if old != new else []


class EpisodeIn(BaseModel):
    episode: str


class ShotIn(EpisodeIn):
    shot: str


# ------------------------------------------------------------------ 1. Creative Director
class CreativeDirector(Agent):
    id, name, capability = "creative_director", "Creative Director", "text.json"
    owns, must_not = "Creative brief", "Write the full script; generate assets"
    priority = "interactive"

    class Input(EpisodeIn):
        title: str
        idea: str = Field(min_length=10)
        lesson: str = ""
        target_seconds: int = 60
        characters: list[str] = Field(default_factory=list)
        locations: list[str] = Field(default_factory=list)

    def requires(self, p, studio):
        return ([Need(key=K.style()[0])] + [Need(key=K.character_spec(c)[0], required=False)
                                            for c in committed_ids(studio, "character_spec")]
                + [Need(key=K.location_spec(l)[0], required=False) for l in committed_ids(studio, "location_spec")])

    def estimate(self, p, studio, model):
        return studio.models.price(model["model_id"], "llm", 1)

    def run(self, ctx):
        p = ctx.payload
        cast = {k.split(".")[1]: v["content"] for k, v in ctx.inputs.items() if k.startswith("character.")}
        locs = {k.split(".")[1]: v["content"] for k, v in ctx.inputs.items() if k.startswith("location.")}
        chars = p.characters or list(cast)[:2]
        unknown = [c for c in chars if c not in cast]
        if unknown:
            raise Blocked(f"unknown character ids: {unknown}", [K.character_spec(c)[0] for c in unknown])

        def mock():
            return {"title": p.title, "idea": p.idea, "lesson": p.lesson or "Sharing is caring",
                    "audience_age": "2-6", "target_seconds": p.target_seconds, "tone": "warm, gentle, funny",
                    "characters": chars, "locations": p.locations or list(locs)[:1],
                    "constraints": ["no danger or scary moments", "short simple sentences"]}
        user = (f"Director's request:\ntitle: {p.title}\nidea: {p.idea}\nlesson: {p.lesson or '(choose one)'}\n"
                f"target_seconds: {p.target_seconds}\nrequested characters: {chars}\nrequested locations: {p.locations}\n\n"
                f"Style: {style_text(ctx)}\nCast:\n" + "\n".join(f"- {c}: {v.get('name')}, {v.get('desc', '').strip()}"
                                                                 for c, v in cast.items())
                + "\nLocations:\n" + "\n".join(f"- {l}: {v.get('desc', '').strip()}" for l, v in locs.items()))
        brief = ctx.json(user, mock)
        brief = CreativeBrief.model_validate({**mock(), **{k: v for k, v in brief.items() if v}}).model_dump()
        ctx.propose("creative_brief", K.brief(p.episode), content=brief)
        return ctx.result(f"Creative brief for '{brief['title']}'")


# ------------------------------------------------------------------ 2. Story Architect
class StoryArchitect(Agent):
    id, name, capability = "story_architect", "Story Architect", "text.json"
    owns, must_not = "Story package / episode script", "Change committed character identity; generate media"
    priority = "interactive"

    class Input(EpisodeIn):
        instruction: str | None = None

    def requires(self, p, studio):
        needs = [Need(key=K.brief(p.episode)[0]), Need(key=K.style()[0]),
                 Need(key=K.script(p.episode)[0], required=bool(p.instruction))]
        needs += [Need(key=K.character_spec(c)[0], required=False) for c in committed_ids(studio, "character_spec")]
        needs += [Need(key=K.location_spec(l)[0], required=False) for l in committed_ids(studio, "location_spec")]
        return needs

    def estimate(self, p, studio, model):
        return studio.models.price(model["model_id"], "llm", 1)

    def run(self, ctx):
        p = ctx.payload
        brief = ctx.content(K.brief(p.episode)[0])
        current = ctx.content(K.script(p.episode)[0])
        base = copy.deepcopy(current) if current else {
            "id": p.episode, "title": brief["title"], "logline": "", "idea": brief["idea"], "lesson": brief["lesson"],
            "target_seconds": brief["target_seconds"], "aspect_ratio": "16:9", "resolution": "720p", "notes": [],
            "scenes": [], "music": {"cues": []}}

        def mock():
            if current and p.instruction:
                new = copy.deepcopy(current)
                sc, sh = new["scenes"][0], new["scenes"][0]["shots"][0]
                for s in new["scenes"]:
                    for x in s["shots"]:
                        if x["id"] in p.instruction:
                            sc, sh = s, x
                sh["action"] = f"{sh['action']} ({p.instruction})"
                return {"scenes": new["scenes"], "music": new.get("music", {})}
            chars, locs = brief["characters"], brief["locations"] or [None]
            n = max(2, round(brief["target_seconds"] / 5 / max(1, len(locs))))
            scenes = []
            for si, loc in enumerate(locs, 1):
                shots = []
                for k in range(1, n + 1):
                    who = chars[(k - 1) % len(chars)]
                    shots.append({"id": f"sc{si}_sh{k}", "camera": CAMERAS[(k - 1) % 3], "move": MOVES[k % 3],
                                  "seconds": 5, "transition": "cut", "characters": chars[:2] if k == 1 else [who],
                                  "action": f"{who} plays happily in shot {k}.",
                                  "dialogue": [{"who": who, "text": "Look at this!", "mode": "native"}], "sfx": "birds"})
                scenes.append({"id": f"sc{si}", "location": loc, "description": f"Scene {si}", "shots": shots})
            return {"logline": brief["idea"], "lesson": brief["lesson"], "scenes": scenes,
                    "music": {"cues": [{"id": "m1", "prompt": "Gentle ukulele, instrumental, no vocals",
                                        "from": scenes[0]["shots"][0]["id"], "to": scenes[-1]["shots"][-1]["id"]}]}}

        cast = {k.split(".")[1]: v["content"] for k, v in ctx.inputs.items() if k.startswith("character.")}
        locs = {k.split(".")[1]: v["content"] for k, v in ctx.inputs.items() if k.startswith("location.")}
        user = (f"Creative brief (committed):\n{json.dumps(brief, ensure_ascii=False)}\n\nStyle: {style_text(ctx)}\n"
                "Cast (use only these ids):\n" + "\n".join(f"- {c}: {v.get('name')}, {v.get('desc', '').strip()}"
                                                          for c, v in cast.items())
                + "\nLocations (use these ids):\n" + "\n".join(f"- {l}: {v.get('desc', '').strip()}" for l, v in locs.items())
                + f"\nCAMERAS: {CAMERAS}\nMOVES: {MOVES}\n")
        if current and p.instruction:
            user += (f"\nCurrent committed script:\n{json.dumps({'scenes': current['scenes'], 'music': current.get('music')}, ensure_ascii=False)}"
                     f"\n\nApply ONLY this change and keep everything else identical (same ids where unchanged):\n{p.instruction}")
        else:
            user += "\nWrite the full shot list now."
        data = ctx.json(user, mock)
        new = copy.deepcopy(base)
        for k in ("logline", "lesson"):
            if data.get(k) and not new.get(k):
                new[k] = data[k]
        new["scenes"] = data.get("scenes", new["scenes"])
        if data.get("music"):
            new["music"] = data["music"]
        for sc in new["scenes"]:
            for sh in sc.get("shots", []):
                sh.setdefault("transition", "cut")
                sh.setdefault("dialogue", [])
        unknown = sorted({c for sc in new["scenes"] for sh in sc["shots"] for c in sh.get("characters", [])} - set(cast))
        if unknown:
            ctx.warnings.append(f"script uses character ids that are not in the bible: {unknown}")
        changed = diff_fields(current or {}, new)
        preserved = [f"scenes[{sc['id']}]" for sc in (current or {}).get("scenes", [])
                     if not any(c.startswith(f"scenes[{sc['id']}]") for c in changed)]
        if current and p.instruction:
            gone = set(EpisodeScript.model_validate(current).shot_ids()) - set(EpisodeScript.model_validate(new).shot_ids())
            if gone:
                ctx.warnings.append(f"revision removed shots {sorted(gone)}")
        ctx.propose("episode_script", K.script(p.episode), content=new)
        return ctx.result(("Revised" if current and p.instruction else "Drafted") + f" script: {len(changed)} change(s)",
                          changed, preserved)


# ------------------------------------------------------------------ 3. Story QA Reviewer
class StoryQA(Agent):
    id, name, capability = "story_qa", "Story QA Reviewer", "text.json"
    owns, must_not = "Story QA report", "Rewrite without proposal; self-approve"
    priority = "qa"
    Input = EpisodeIn

    def requires(self, p, studio):
        return [Need(key=K.script(p.episode)[0]), Need(key=K.brief(p.episode)[0], required=False)] + [
            Need(key=K.character_spec(c)[0], required=False) for c in committed_ids(studio, "character_spec")]

    def estimate(self, p, studio, model):
        return studio.models.price(model["model_id"], "llm", 1)

    def run(self, ctx):
        ep = ctx.payload.episode
        s = script_of(ctx, ep)
        cast = {k.split(".")[1] for k in ctx.inputs if k.startswith("character.")} | {"narrator"}
        findings, n = [], 0
        total = sum(float(sh.get("seconds", 5)) for sc in s["scenes"] for sh in sc["shots"])
        for sc in s.get("scenes", []):
            for sh in sc["shots"]:
                for who in {d["who"] for d in sh.get("dialogue", [])} | set(sh.get("characters", [])):
                    if who not in cast:
                        n += 1
                        findings.append(QAFinding(finding_id=f"qa_story_{n}", scope="shot", target_id=sh["id"],
                                                  severity="major", category="continuity",
                                                  description=f"unknown character id '{who}'",
                                                  recommended_action="edit", blocks_release=False))
                for d in sh.get("dialogue", []):
                    if len(d["text"].split()) > 12:
                        n += 1
                        findings.append(QAFinding(finding_id=f"qa_story_{n}", scope="shot", target_id=sh["id"],
                                                  severity="minor", category="pacing",
                                                  description="line longer than 12 words", observed=d["text"],
                                                  recommended_action="edit"))
        target = s.get("target_seconds") or (ctx.content(K.brief(ep)[0]) or {}).get("target_seconds")
        if target and abs(total - target) / target > 0.25:
            n += 1
            findings.append(QAFinding(finding_id=f"qa_story_{n}", scope="timeline", target_id=ep, severity="minor",
                                      category="pacing", description=f"runtime {total:.0f}s vs target {target}s",
                                      recommended_action="edit"))

        def mock():
            return {"scores": {k: 8 for k in ("story_fidelity", "character_continuity", "pacing_edit")},
                    "findings": [], "decision": "PASS", "summary": "Gentle, clear, age-appropriate."}
        brief = ctx.content(K.brief(ep)[0])
        bible = {k.split(".")[1]: ctx.content(k) for k in ctx.inputs if k.startswith("character.")}
        review = ctx.json(
            "Validate this script strictly. Besides the rubric, flag as findings: anything that contradicts the "
            "brief (idea, lesson, cast, places, length); any character, prop, place or event not established by the "
            "brief/script (hallucination); any description that contradicts a character's bible (species, colours, "
            "clothing, voice); props or wardrobe that change between shots without being shown (continuity drift); "
            "lines a 2-6 year old could not follow. Name the exact shot id for each finding. Do not invent problems: "
            "if something is fine, say nothing about it. Each finding: {target_id: exact shot id, severity: "
            "critical|major|minor, category: safety|story|continuity|pacing|audio|visual, description, expected, "
            "observed, recommended_action: edit}.\n\n"
            f"BRIEF (committed):\n{json.dumps(brief, ensure_ascii=False) if brief else 'none'}\n\n"
            f"CHARACTER BIBLE (committed):\n{json.dumps(bible, ensure_ascii=False)}\n\n"
            f"SCRIPT UNDER REVIEW:\n{json.dumps(s, ensure_ascii=False)}", mock)
        for i, f in enumerate(review.get("findings", []), 1):
            try:
                findings.append(coerce_finding(f, f"qa_llm_{i}"))
            except Exception:  # noqa: BLE001
                ctx.warnings.append(f"dropped malformed finding: {str(f)[:120]}")
        rep = QAReport(scope="timeline", target_id=ep, scores=review.get("scores", {}), findings=findings,
                       decision=review.get("decision", "CONDITIONAL"), summary=review.get("summary", ""))
        rep.decision = rep.enforced_decision()
        ctx.propose("qa_report", K.story_qa(ep), content=rep.model_dump())
        return ctx.result(f"Story QA: {rep.decision} ({len(findings)} finding(s))")


# ------------------------------------------------------------------ 4/5. Character + Environment designers
class CharacterDesigner(Agent):
    id, name, capability = "character_designer", "Character Designer", "image.generate"
    owns, must_not = "Character Bible, model sheets", "Silently change locked traits"

    class Input(BaseModel):
        character: str
        mode: Literal["sheet", "spec"] = "sheet"
        spec: dict | None = None

    def requires(self, p, studio):
        return [Need(key=K.character_spec(p.character)[0], required=p.mode == "sheet"),
                Need(key=K.style()[0], required=p.mode == "sheet")]

    def estimate(self, p, studio, model):
        return studio.models.price(model["model_id"], "image", 1) if p.mode == "sheet" else 0.0

    def run(self, ctx):
        p = ctx.payload
        cur = ctx.content(K.character_spec(p.character)[0])
        if p.mode == "spec":
            new = {**(cur or {}), **(p.spec or {}), "id": p.character}
            if cur and cur.get("locked"):
                changed = [k for k in ("name", "desc") if new.get(k) != cur.get(k)]
                if changed:
                    raise Blocked(f"{cur['name']} is locked; unlock first to change {changed}")
            ctx.propose("character_spec", K.character_spec(p.character), content=new)
            return ctx.result(f"Character spec for {new.get('name', p.character)}", diff_fields(cur or {}, new))
        prompt = (f"Character model sheet for an animated series. {style_text(ctx)}\n"
                  f"Character: {cur['name']}, {cur['desc'].strip()}.\n"
                  "Plain white background: full body turnaround (front, three-quarter, side, back) on top, six "
                  "facial expressions below (happy, laughing, surprised, sad, sleepy, curious), plus two mouth "
                  "shapes while talking. Same proportions, colors and outfit in every view. No text.")
        img = ctx.image(prompt, [], aspect_ratio="16:9", size="2K")
        ctx.propose("character_sheet", K.character_sheet(p.character), media=img)
        return ctx.result(f"Model sheet for {cur['name']}")


class EnvironmentDesigner(Agent):
    id, name, capability = "environment_designer", "Environment / Prop Designer", "image.generate"
    owns, must_not = "World Bible, backgrounds", "Change story facts"

    class Input(BaseModel):
        location: str
        mode: Literal["plate", "spec"] = "plate"
        spec: dict | None = None

    def requires(self, p, studio):
        return [Need(key=K.location_spec(p.location)[0], required=p.mode == "plate"),
                Need(key=K.style()[0], required=p.mode == "plate")]

    def estimate(self, p, studio, model):
        return studio.models.price(model["model_id"], "image", 1) if p.mode == "plate" else 0.0

    def run(self, ctx):
        p = ctx.payload
        cur = ctx.content(K.location_spec(p.location)[0])
        if p.mode == "spec":
            new = {**(cur or {}), **(p.spec or {}), "id": p.location}
            ctx.propose("location_spec", K.location_spec(p.location), content=new)
            return ctx.result(f"Location spec for {p.location}", diff_fields(cur or {}, new))
        prompt = (f"Background plate for an animated series, no characters. {style_text(ctx)}\n"
                  f"Location: {cur['desc'].strip()}. Wide establishing view, eye level, lots of space to move.")
        ctx.propose("location_plate", K.location_plate(p.location), media=ctx.image(prompt, []))
        return ctx.result(f"Background plate for {p.location}")


# ------------------------------------------------------------------ 6. Storyboard Director
class StoryboardDirector(Agent):
    id, name, capability = "storyboard_director", "Storyboard Director", "text.json"
    owns, must_not = "Shot manifest", "Generate final video or change the script"
    Input = EpisodeIn

    def requires(self, p, studio):
        s = committed_script(studio, p.episode)
        chars = sorted({c for sc in s.get("scenes", []) for sh in sc.get("shots", []) for c in sh.get("characters", [])})
        locs = sorted({sc.get("location") for sc in s.get("scenes", []) if sc.get("location")})
        return (script_needs(studio, p.episode) + [Need(key=K.style()[0])]
                + [Need(key=K.character_spec(c)[0]) for c in chars]
                + [Need(key=K.location_spec(l)[0], required=False) for l in locs])

    def estimate(self, p, studio, model):
        return studio.models.price(model["model_id"], "llm", 1)

    def run(self, ctx):
        ep = ctx.payload.episode
        s = script_of(ctx, ep)
        cast = {k.split(".")[1]: v["content"] for k, v in ctx.inputs.items() if k.startswith("character.")}

        def mock():
            return {"shots": [{"shot_id": sh["id"], "scene_id": sc["id"], "camera": sh.get("camera", "medium"),
                               "move": sh.get("move", "static"), "framing": f"{sh.get('camera', 'medium')} on "
                               + ", ".join(sh.get("characters", [])), "location": sc.get("location"),
                               "characters": sh.get("characters", []),
                               "keyframe_prompt": f"{sh.get('camera', 'medium')} shot. {sh['action']}",
                               "continuity_notes": [], "animate": bool(sh.get("dialogue") or sh.get("move") != "static")}
                              for sc in s["scenes"] for sh in sc["shots"]]}
        user = (f"Committed script:\n{json.dumps(s, ensure_ascii=False)}\n\nCast:\n"
                + "\n".join(f"- {c}: {v.get('name')}, {v.get('desc', '').strip()}" for c, v in cast.items())
                + f"\n\nSeries art style (added to every image automatically): {style_text(ctx)}\n"
                "Write each keyframe_prompt about content and composition only (who, where, pose, expression, "
                "props, camera). Never name a rendering style, medium, studio or other show.")
        out = ctx.json(user, mock)
        for x in out.get("shots", []):
            x["keyframe_prompt"], dropped = strip_style(str(x.get("keyframe_prompt", "")))
            if dropped:
                ctx.warnings.append(f"{x.get('shot_id')}: removed off-bible style text: {' '.join(dropped)[:160]}")
        board = Storyboard.model_validate({"episode_id": ep, "shots": out.get("shots", [])})
        want = [sh["id"] for sc in s["scenes"] for sh in sc["shots"]]
        got = [x.shot_id for x in board.shots]
        if got != want:
            raise Blocked(f"storyboard shots {got} do not match the script's shots {want}")
        ctx.propose("storyboard", K.storyboard(ep), content=board.model_dump())
        return ctx.result(f"Storyboard: {len(got)} shots, {sum(x.animate for x in board.shots)} animated")


# ------------------------------------------------------------------ 7. Visual Artist
class VisualArtist(Agent):
    id, name, capability = "visual_artist", "Visual Artist", "image.reference_edit"
    owns, must_not = "Keyframes / production images", "Alter story beats or locked identity"
    class Input(ShotIn):
        fix_notes: str | None = Field(default=None, max_length=2000,
                                      description="reviewer findings to correct in this regeneration")

    def _shot(self, studio, p):
        v = studio.store.current(K.storyboard(p.episode)[0])
        for x in ((v or {}).get("content") or {}).get("shots", []):
            if x["shot_id"] == p.shot:
                return x
        return None

    def requires(self, p, studio):
        x = self._shot(studio, p) or {}
        return ([Need(key=K.storyboard(p.episode)[0]), Need(key=K.style()[0])]
                + [Need(key=K.character_sheet(c)[0]) for c in x.get("characters", [])[:4]]
                + [Need(key=K.character_spec(c)[0]) for c in x.get("characters", [])[:4]]
                + ([Need(key=K.location_plate(x["location"])[0], required=False)] if x.get("location") else []))

    def estimate(self, p, studio, model):
        return studio.models.price(model["model_id"], "image", 1)

    def run(self, ctx):
        p = ctx.payload
        x = next((s for s in ctx.content(K.storyboard(p.episode)[0])["shots"] if s["shot_id"] == p.shot), None)
        if not x:
            raise Blocked(f"shot {p.shot} is not in the committed storyboard")
        refs, legend = [], []
        for c in x["characters"][:4]:
            m = ctx.media(K.character_sheet(c)[0])
            if m:
                refs.append(m)
                legend.append(f"<IMAGE_REF_{len(legend)}> is the model sheet of {ctx.content(K.character_spec(c)[0])['name']}")
        plate = ctx.media(K.location_plate(x["location"])[0]) if x.get("location") else None
        if plate:
            refs.append(plate)
            legend.append(f"<IMAGE_REF_{len(legend)}> is the location background")
        names = ", ".join(ctx.content(K.character_spec(c)[0])["name"] for c in x["characters"]) or "no characters"
        prompt = (f"{'; '.join(legend)}.\nOne frame from the episode. {style_text(ctx)}\n"
                  f"Camera: {x['camera']} shot. Characters in frame: {names}; each must match their model sheet exactly "
                  "(species, colors, proportions, outfit, no added features). Keep relative sizes true to each "
                  "character's description and the same in every shot (a tiny mouse stays tiny next to a panda cub); "
                  "keep the garden layout the same as the location background. No extra characters, no text.\n"
                  f"Shot: {x['keyframe_prompt']}\nContinuity: {'; '.join(x['continuity_notes']) or 'none'}"
                  + (f"\nThe previous version was rejected by the reviewer. Fix exactly this: {p.fix_notes}"
                     if p.fix_notes else ""))
        img = ctx.image(prompt, refs)
        ctx.propose("keyframe", K.keyframe(p.episode, p.shot), media=img)
        sheets = [m for m in refs if m is not plate]
        legend = [f"attachment {i + 1}: {l.split(' is ', 1)[1]}"
                  for i, l in enumerate(e for e in legend if "model sheet" in e)]
        r = ctx.check(p.shot, KEYFRAME_CHECK.format(shot=x["keyframe_prompt"], names=names)
                      + "\n".join(legend + [f"attachment {len(sheets) + 1}: the new keyframe"]), sheets + [img])
        return ctx.result(f"Keyframe for {p.shot} · {check_label(r)}")


# ------------------------------------------------------------------ 8. Animation Director
class AnimationDirector(Agent):
    id, name, capability = "animation_director", "Animation Director", "video.image_to_video"
    owns, must_not = "Video clips", "Change approved composition without proposal"
    class Input(ShotIn):
        fix_notes: str | None = Field(default=None, max_length=2000,
                                      description="reviewer findings to correct in this regeneration")

    def requires(self, p, studio):
        s = committed_script(studio, p.episode)
        try:
            _, sh = find_shot(s, p.shot)
            chars = sh.get("characters", [])[:3]
        except Blocked:
            chars = []
        return ([Need(key=K.script(p.episode)[0]), Need(key=K.keyframe(p.episode, p.shot)[0]), Need(key=K.style()[0])]
                + [Need(key=K.character_spec(c)[0]) for c in chars]
                + [Need(key=K.character_sheet(c)[0], required=False) for c in chars])

    def estimate(self, p, studio, model):
        s = committed_script(studio, p.episode)
        try:
            secs = float(find_shot(s, p.shot)[1].get("seconds", 5))
        except Blocked:
            secs = 5
        return studio.models.price(model["model_id"], "video", secs, {"resolution": s.get("resolution", "720p")})

    def run(self, ctx):
        p = ctx.payload
        s = script_of(ctx, p.episode)
        _, sh = find_shot(s, p.shot)
        refs, legend = [ctx.media(K.keyframe(p.episode, p.shot)[0])], ["<IMAGE_REF_0> is the exact first frame"]
        speech = []
        for c in sh.get("characters", [])[:3]:
            m, spec = ctx.media(K.character_sheet(c)[0]), ctx.content(K.character_spec(c)[0])
            if m:
                refs.append(m)
                legend.append(f"<IMAGE_REF_{len(legend)}> is the model sheet of {spec['name']}")
        for d in sh.get("dialogue", []):
            spec = ctx.content(K.character_spec(d["who"])[0]) if d["who"] != "narrator" else None
            if d.get("mode", "native") == "native" and spec:
                v = spec.get("voice") or {}
                speech.append(f'{spec["name"]} speaks on camera with clear lip-sync, in a {v.get("style", "cheerful")} '
                              f'voice, saying exactly: "{d["text"]}"')
        audio = (" ".join(speech) + ". Besides that, only soft ambient sound and small foley. No music."
                 if speech else "Audio: soft ambient sound and small foley only. No speech, no music.")
        prompt = (f"{'; '.join(legend)}.\nAnimate this shot starting exactly from <IMAGE_REF_0>. {style_text(ctx)}\n"
                  f"Framing: keep the framing of <IMAGE_REF_0> (it already is the {sh.get('camera')} shot); camera move: "
                  f"{sh.get('move', 'static')}, slow and small. Keep every character's size and position as in "
                  f"<IMAGE_REF_0> unless the action moves them.\nAction: {sh['action']}\n{audio}\n"
                  "Lively, expressive cartoon acting: body motion, gestures, facial expressions. Keep every character "
                  "exactly on model (no added features, no growing or shrinking). No text on screen."
                  + (f"\nThe previous version was rejected by the reviewer. Fix exactly this: {p.fix_notes}"
                     if p.fix_notes else ""))
        clip = ctx.video(prompt, refs, aspect_ratio=s.get("aspect_ratio", "16:9"),
                         resolution=s.get("resolution", "720p"), seconds=float(sh.get("seconds", 5)))
        ctx.propose("clip", K.clip(p.episode, p.shot), media=clip)
        r = ctx.check(p.shot, CLIP_CHECK.format(action=sh.get("action", ""), dialogue=json.dumps(
            sh.get("dialogue", []), ensure_ascii=False)) + "\n".join(
            [f"attachment 1: the approved keyframe the clip must start from"]
            + [f"attachment {i + 2}: {l.split(' is ', 1)[1]}" for i, l in enumerate(legend[1:])]
            + [f"attachment {len(refs) + 1}: the new animated clip"]), refs + [clip])
        return ctx.result(f"Clip for {p.shot} · {check_label(r)}")


# ------------------------------------------------------------------ 9. Voice Director
class VoiceDirector(Agent):
    id, name, capability = "voice_director", "Voice Director", "speech.tts"
    owns, must_not = "Speech assets", "Change script text silently"

    class Input(ShotIn):
        line: int = 0

    def _line(self, studio, p):
        _, sh = find_shot(committed_script(studio, p.episode), p.shot)
        if p.line >= len(sh.get("dialogue", [])):
            raise Blocked(f"shot {p.shot} has no line {p.line}")
        return sh["dialogue"][p.line]

    def requires(self, p, studio):
        try:
            who = self._line(studio, p)["who"]
        except Blocked:
            who = "narrator"
        return [Need(key=K.script(p.episode)[0]), Need(key=K.style()[0])] + (
            [Need(key=K.character_spec(who)[0])] if who != "narrator" else [])

    def estimate(self, p, studio, model):
        return studio.models.price(model["model_id"], "tts", 3)

    def run(self, ctx):
        p = ctx.payload
        _, sh = find_shot(script_of(ctx, p.episode), p.shot)
        d = sh["dialogue"][p.line]
        if d["who"] == "narrator":
            v = (ctx.content(K.style()[0]) or {}).get("narrator", {}).get("voice") or {"tts": "Sulafat", "style": "warm"}
        else:
            v = ctx.content(K.character_spec(d["who"])[0]).get("voice") or {"tts": "Puck", "style": "cheerful"}
        audio = ctx.speak(d["text"], v.get("tts", "Puck"), v.get("style", "cheerful"))
        ctx.propose("dialogue_line", K.line(p.episode, p.shot, p.line, d["who"]), media=audio)
        return ctx.result(f"Line {p.shot}#{p.line} ({d['who']})")


# ------------------------------------------------------------------ 10. Sound / Music Designer
class SoundDesigner(Agent):
    id, name, capability = "sound_designer", "Sound / Music Designer", "music.generate"
    owns, must_not = "Music, ambience, SFX", "Use assets without recorded rights"

    class Input(EpisodeIn):
        cue: str

    def requires(self, p, studio):
        return [Need(key=K.script(p.episode)[0])]

    def estimate(self, p, studio, model):
        return studio.models.price(model["model_id"], "music", 1)

    def run(self, ctx):
        p = ctx.payload
        cue = next((c for c in script_of(ctx, p.episode).get("music", {}).get("cues", []) if c["id"] == p.cue), None)
        if not cue:
            raise Blocked(f"music cue {p.cue} is not in the committed script")
        prompt = cue["prompt"] if "no vocals" in cue["prompt"].lower() else cue["prompt"] + " Instrumental only, no vocals."
        ctx.propose("music_cue", K.music(p.episode, p.cue), media=ctx.music(prompt))
        ctx.assumptions.append("licence: generated original music (provider terms apply)")
        return ctx.result(f"Music cue {p.cue}")


# ------------------------------------------------------------------ 11. Continuity Supervisor
class ContinuitySupervisor(Agent):
    id, name, capability = "continuity_supervisor", "Continuity Supervisor", "vision.understand"
    owns, must_not = "Issue report", "Commit creative changes or replace assets"
    priority = "qa"

    class Input(EpisodeIn):
        shots: list[str] | None = None
        media: Literal["keyframes", "clips"] = "keyframes"

    def _ids(self, studio, p):
        s = committed_script(studio, p.episode)
        ids = [sh["id"] for sc in s.get("scenes", []) for sh in sc.get("shots", [])]
        return [i for i in ids if not p.shots or i in p.shots]

    def _cast(self, studio, p):
        s = committed_script(studio, p.episode)
        ids = set(self._ids(studio, p))
        return sorted({c for sc in s.get("scenes", []) for sh in sc.get("shots", []) if sh["id"] in ids
                       for c in sh.get("characters", [])})

    def requires(self, p, studio):
        clips = [Need(key=K.clip(p.episode, i)[0], required=False) for i in self._ids(studio, p)] \
            if p.media == "clips" else []
        return ([Need(key=K.script(p.episode)[0]), Need(key=K.storyboard(p.episode)[0], required=False)]
                + [Need(key=K.keyframe(p.episode, i)[0], required=False) for i in self._ids(studio, p)] + clips
                + [Need(key=K.character_sheet(c)[0], required=False) for c in self._cast(studio, p)])

    def estimate(self, p, studio, model):
        n = len(self._ids(studio, p)) if p.media == "clips" else 1
        return studio.models.price(model["model_id"], "qa", 1) * n

    def _clips(self, ctx):
        """One validator call per clip: the clip, its starting keyframe and the model sheets."""
        p = ctx.payload
        shots = {sh["id"]: sh for sc in script_of(ctx, p.episode).get("scenes", []) for sh in sc["shots"]}
        findings, n_seen = [], 0
        for i in self._ids(ctx.studio, p):
            ck, kk = K.clip(p.episode, i)[0], K.keyframe(p.episode, i)[0]
            if ck not in ctx.inputs:
                findings.append(QAFinding(finding_id=f"qa_clip_{i}", scope="shot", target_id=i, severity="major",
                                          category="technical", description="clip is missing or stale",
                                          recommended_action="regenerate"))
                continue
            sh = shots.get(i, {})
            refs, legend = [], []
            for c in sh.get("characters", []):
                m = ctx.media(K.character_sheet(c)[0])
                if m:
                    refs.append(m)
                    legend.append(f"attachment {len(refs)}: model sheet for '{c}'")
            if kk in ctx.inputs:
                refs.append(ctx.media(kk))
                legend.append(f"attachment {len(refs)}: the approved keyframe the clip must start from")
            legend.append(f"attachment {len(refs) + 1}: the animated clip of shot {i}")
            r = ctx.review(
                "Validate this animated clip. Compare it with the approved keyframe and the model sheets and the "
                f"shot's script. Script action: {sh.get('action', '')}. Dialogue: {sh.get('dialogue', [])}. Report "
                "findings (target_id = the shot id, observed with approximate second): a character changing size, "
                "shape, colours or features during the clip or versus the keyframe/model sheet; framing that "
                "departs from the keyframe; a missing or extra character; morphing, extra limbs, flicker; wrong or "
                "missing speech, wrong voice, music in the clip; text on screen; anything unsafe. Severity, judged as "
                "a parent watching a preschool cartoon would notice it: critical = unsafe, or a character is "
                "unrecognisable; major = a character is clearly the wrong size or look, a required character is "
                "missing, dialogue is cut off / missing / said by the wrong character, or obvious morphing; minor = "
                "everything else (framing or camera differing from the keyframe, small flicker, small detail "
                "changes, loose lip-sync). Do not report the same issue twice. Only report what you see or hear. Return JSON {findings:[{target_id, severity, category, "
                "description, observed, expected, recommended_action}]}.\n" + "\n".join(legend),
                refs + [ctx.media(ck)], lambda: {"findings": []})
            n_seen += 1
            for n, f in enumerate(r.get("findings", []), 1):
                try:
                    findings.append(coerce_finding({**f, "target_id": f.get("target_id") or i}, f"qa_clip_{i}_{n}"))
                except Exception:  # noqa: BLE001
                    ctx.warnings.append("dropped malformed finding")
        rep = QAReport(scope="scene", target_id=p.episode, findings=findings,
                       decision="PASS" if not findings else "CONDITIONAL",
                       summary=f"{n_seen} clip(s) inspected, {len(findings)} finding(s)")
        rep.decision = rep.enforced_decision()
        ctx.propose("qa_report", K.continuity_qa(p.episode), content=rep.model_dump())
        return ctx.result(f"Clip continuity: {rep.decision}")

    def run(self, ctx):
        p = ctx.payload
        if p.media == "clips":
            return self._clips(ctx)
        ids = self._ids(ctx.studio, p)
        findings, media = [], []
        for i in ids:
            key = K.keyframe(p.episode, i)[0]
            a = ctx.studio.store.artifact(key)
            if key not in ctx.inputs:
                why = "is stale (upstream changed)" if a and a["stale"] else "is missing"
                findings.append(QAFinding(finding_id=f"qa_cont_{i}", scope="shot", target_id=i, severity="major",
                                          category="technical", description=f"keyframe {why}",
                                          recommended_action="regenerate"))
            else:
                media.append(ctx.media(key))

        def mock():
            return {"findings": []}
        if media:
            shots = {sh["id"]: sh for sc in script_of(ctx, p.episode).get("scenes", []) for sh in sc["shots"]}
            refs, legend = [], []
            for c in self._cast(ctx.studio, p):
                m = ctx.media(K.character_sheet(c)[0])
                if m:
                    refs.append(m)
                    legend.append(f"image {len(refs)}: model sheet for '{c}' (the approved, authoritative look)")
            frames = [i for i in ids if K.keyframe(p.episode, i)[0] in ctx.inputs]
            for n, i in enumerate(frames, len(refs) + 1):
                sh = shots.get(i, {})
                legend.append(f"image {n}: keyframe of shot {i}. Script: {sh.get('action') or sh.get('keyframe', '')} "
                              f"Characters that must appear: {sh.get('characters', [])}")
            r = ctx.review(
                "You are validating generated keyframes. Compare each keyframe with the model sheets and the script "
                "line for its shot. Report as findings (target_id = shot id): identity drift from a model sheet "
                "(species, colours, markings, clothing, proportions); a required character missing or an extra "
                "character present; the image contradicting the script action; props/wardrobe changing between "
                "consecutive shots unless the script says so; any text, letters, logos or watermarks; anything "
                "frightening or unsafe for ages 2-6. Severity: critical for safety or a wrong/unrecognisable "
                "character, major for drift or script mismatch, minor for small details. Only report what you can "
                "actually see; do not guess. Return JSON {findings:[{target_id, severity, category, description, "
                "observed, expected, recommended_action}]}.\n\n" + "\n".join(legend), refs + media, mock)
            for n, f in enumerate(r.get("findings", []), 1):
                try:
                    findings.append(coerce_finding(f, f"qa_cv_{n}"))
                except Exception:  # noqa: BLE001
                    ctx.warnings.append("dropped malformed finding")
        else:
            ctx.warnings.append("no media supplied: visual continuity was not inspected")
        rep = QAReport(scope="scene", target_id=p.episode, findings=findings,
                       decision="PASS" if not findings else "CONDITIONAL",
                       summary=f"{len(media)} keyframe(s) inspected, {len(findings)} finding(s)")
        rep.decision = rep.enforced_decision()
        ctx.propose("qa_report", K.continuity_qa(p.episode), content=rep.model_dump())
        return ctx.result(f"Continuity: {rep.decision}")


# ------------------------------------------------------------------ 12. Executive Editor / QA
class ExecutiveEditor(Agent):
    id, name, capability = "executive_editor", "Executive Editor / QA", "qa.multimodal"
    owns, must_not = "Timeline manifest + final QA", "Publish or give final user approval"

    class Input(EpisodeIn):
        mode: Literal["timeline"] = "timeline"
        dub_shots: list[str] = Field(default_factory=list, description="use the recorded voice line instead of "
                                     "the clip's own speech (cut-off or wrong-speaker native dialogue)")

    def requires(self, p, studio):
        s = committed_script(studio, p.episode)
        needs = [Need(key=K.script(p.episode)[0]), Need(key=K.storyboard(p.episode)[0], required=False)]
        for sc in s.get("scenes", []):
            for sh in sc.get("shots", []):
                needs += [Need(key=K.clip(p.episode, sh["id"])[0], required=False),
                          Need(key=K.keyframe(p.episode, sh["id"])[0], required=False)]
                needs += [Need(key=K.line(p.episode, sh["id"], i, d["who"])[0], required=False)
                          for i, d in enumerate(sh.get("dialogue", []))]
        needs += [Need(key=K.music(p.episode, c["id"])[0], required=False) for c in s.get("music", {}).get("cues", [])]
        return needs

    def run(self, ctx):
        p = ctx.payload
        s = script_of(ctx, p.episode)

        def ref(key):
            v = ctx.inputs[key]
            return ArtifactRef(artifact_id=v["artifact_id"], logical_key=key, version=v["version"], hash=v["content_hash"])
        clips, audio, t, missing, starts = [], [], 0.0, [], {}
        for sc in s["scenes"]:
            for sh in sc["shots"]:
                ck, kk = K.clip(p.episode, sh["id"])[0], K.keyframe(p.episode, sh["id"])[0]
                if ck not in ctx.inputs and kk not in ctx.inputs:
                    missing.append(kk)
                    continue
                dur = float(sh.get("seconds", 5))
                starts[sh["id"]] = (t, t + dur)
                has_clip = ck in ctx.inputs
                clips.append(TimelineClip(shot_id=sh["id"], video=ref(ck) if has_clip else None,
                                          still=None if has_clip else ref(kk), start_s=round(t, 3),
                                          duration_s=dur, transition=sh.get("transition", "cut")))
                at = t + 0.3
                for i, d in enumerate(sh.get("dialogue", [])):
                    lk = K.line(p.episode, sh["id"], i, d["who"])[0]
                    # stills have no native voice; the editor may also dub over a clip's own speech
                    dub = d.get("mode", "native") == "dub" or not has_clip or sh["id"] in p.dub_shots
                    item = {"shot_id": sh["id"], "who": d["who"], "text": d["text"], "start_s": round(at, 3)}
                    if dub and lk in ctx.inputs:
                        audio.append({"track": "dialogue", "ref": ref(lk).model_dump(), **item,
                                      "over_clip_speech": has_clip and sh["id"] in p.dub_shots})
                    else:
                        audio.append({"track": "caption", **item})
                    at += max(1.2, 0.33 * len(d["text"].split()))
                t += dur
        if missing:
            raise Blocked("shots without a committed, fresh clip or keyframe", missing)

        def at_time(x, end=False):
            if isinstance(x, (int, float)):
                return float(x)
            if isinstance(x, str) and x in starts:
                return starts[x][1 if end else 0]
            return None
        for c in s.get("music", {}).get("cues", []):
            mk = K.music(p.episode, c["id"])[0]
            if mk in ctx.inputs:
                audio.append({"track": "music", "ref": ref(mk).model_dump(), "cue": c["id"],
                              "start_s": at_time(c.get("from")) or 0.0, "end_s": at_time(c.get("to"), True) or t,
                              "duck_under_dialogue": True})
        tl = Timeline(episode_id=p.episode, clips=clips, audio=audio, resolution=s.get("resolution", "720p"),
                      aspect_ratio=s.get("aspect_ratio", "16:9"))
        stills = sum(1 for c in clips if c.still)
        if stills:
            ctx.warnings.append(f"{stills} shot(s) use a still keyframe (no committed clip)")
        ctx.propose("timeline", K.timeline(p.episode), content=json.loads(tl.model_dump_json()))
        return ctx.result(f"Timeline: {len(clips)} clips, {t:.1f}s, {len(audio)} audio item(s)")


# ------------------------------------------------------------------ 13. Renderer (local FFmpeg, no model cost)
class Renderer(Agent):
    id, name, capability = "renderer", "Renderer", "render.ffmpeg"
    owns, must_not = "Final MP4 + subtitles", "Change any creative asset"
    priority = "stage"

    class Input(EpisodeIn):
        preview: bool = False

    def _timeline(self, studio, ep):
        v = studio.store.current(K.timeline(ep)[0])
        return (v or {}).get("content") or {}

    def requires(self, p, studio):
        tl = self._timeline(studio, p.episode)
        keys = [c[k]["logical_key"] for c in tl.get("clips", []) for k in ("video", "still") if c.get(k)]
        keys += [a["ref"]["logical_key"] for a in tl.get("audio", []) if a.get("ref")]
        return [Need(key=K.timeline(p.episode)[0])] + [Need(key=k) for k in keys]

    def run(self, ctx):
        import tempfile
        from pathlib import Path
        from .. import render as R
        ep, tl = ctx.payload.episode, ctx.content(K.timeline(ctx.payload.episode)[0])
        with tempfile.TemporaryDirectory() as td:
            work = Path(td)

            def file(key):
                m = ctx.media(key)
                f = work / (key.replace("/", "_") + m.suffix)
                f.write_bytes(m.data)
                return f
            native = {a["shot_id"] for a in tl["audio"] if a.get("track") == "caption"}
            redub = {a["shot_id"] for a in tl["audio"] if a.get("over_clip_speech")}
            segs = [R.Segment(file((c.get("video") or c.get("still"))["logical_key"]), c["duration_s"],
                              c.get("transition", "cut"), native_audio=c["shot_id"] in native or not c.get("video"),
                              clip_volume=0.1 if c["shot_id"] in redub else None)
                    for c in tl["clips"]]
            dlg = [R.Placed(file(a["ref"]["logical_key"]), a["start_s"]) for a in tl["audio"] if a["track"] == "dialogue"]
            mus = [R.Placed(file(a["ref"]["logical_key"]), a.get("start_s", 0), a.get("end_s")) for a in tl["audio"]
                   if a["track"] == "music"]
            out = work / "final.mp4"
            dur = R.render(R.Plan(segs, dlg, mus, tl.get("resolution", "720p")), out, work / "tmp",
                           preview=ctx.payload.preview)
            cues = []
            for a in sorted((a for a in tl["audio"] if a.get("text")), key=lambda a: a["start_s"]):
                ln = R.probe(work / (a["ref"]["logical_key"].replace("/", "_") + ".wav")) if a.get("ref") else 0
                cues.append((a["start_s"], a["start_s"] + (ln or max(1.2, 0.33 * len(a["text"].split()))), a["text"]))
            ctx.propose("final_video", K.final(ep), media=Media(out.read_bytes(), ".mp4", "video/mp4"))
            ctx.propose("subtitles", K.subtitles(ep), media=Media(R.srt(cues).encode(), ".srt", "application/x-subrip"))
        stills = sum(1 for c in tl["clips"] if not c.get("video"))
        if stills:
            ctx.warnings.append(f"{stills} shot(s) are still keyframes")
        return ctx.result(f"Rendered {dur:.1f}s at {'360p preview' if ctx.payload.preview else tl.get('resolution')}"
                          f" with {len(dlg)} dubbed line(s) and {len(mus)} music cue(s)")


# ------------------------------------------------------------------ 14. Final QA (validator watches the render)
class FinalQA(Agent):
    id, name, capability = "final_qa", "Final QA Reviewer", "video.understand"
    owns, must_not = "Final QA report", "Edit or approve the episode"
    priority = "qa"
    Input = EpisodeIn

    def requires(self, p, studio):
        s = committed_script(studio, p.episode)
        cast = sorted({c for sc in s.get("scenes", []) for sh in sc.get("shots", []) for c in sh.get("characters", [])})
        return ([Need(key=K.final(p.episode)[0]), Need(key=K.script(p.episode)[0]),
                 Need(key=K.brief(p.episode)[0], required=False), Need(key=K.subtitles(p.episode)[0], required=False)]
                + [Need(key=K.character_sheet(c)[0], required=False) for c in cast])

    def estimate(self, p, studio, model):
        return studio.models.price(model["model_id"], "qa", 1)

    def run(self, ctx):
        ep = ctx.payload.episode
        s = script_of(ctx, ep)
        refs, legend = [], []
        for k in sorted(x for x in ctx.inputs if x.startswith("character.")):
            m = ctx.media(k)
            if m:
                refs.append(m)
                legend.append(f"image {len(refs)}: model sheet for '{k.split('.')[1]}'")
        video = ctx.media(K.final(ep)[0])
        shots = [{"id": sh["id"], "seconds": sh.get("seconds", 5), "action": sh.get("action"),
                  "characters": sh.get("characters", []), "dialogue": sh.get("dialogue", [])}
                 for sc in s["scenes"] for sh in sc["shots"]]

        def mock():
            return {"scores": {"story_fidelity": 8, "character_continuity": 8, "visual_quality": 8,
                               "animation_quality": 8, "audio_quality": 8, "safety": 10},
                    "findings": [], "decision": "PASS", "summary": "Mock review."}
        frames = sample_frames(video, [round(st + 0.5 * d, 2) for st, d in _shot_times(shots)])
        subs = ctx.media(K.subtitles(ep)[0])
        transcript = subs.data.decode("utf-8", "replace")[:6000] if subs else "(no subtitles)"
        if frames:  # one still per shot + the transcript: far smaller and faster than uploading the whole video
            media = refs + [f for _, f in frames]
            what = ("The episode is given as one still per shot, in order (attachments after the model sheets: "
                    + ", ".join(f"shot {sh['id']} at {ts}s" for (ts, _), sh in zip(frames, shots))
                    + f"), plus the dialogue transcript (SRT) below. Judge audio only from the transcript and the "
                    f"shot list.\nTRANSCRIPT:\n{transcript}\n")
        else:
            media, what = refs + [video], "last attachment: the final video.\n"
        r = None
        for _ in range(2):  # 2-minute limit, one retry, then "review manually" instead of hanging
            try:
                r = ctx._m(ctx.provider.review(ctx.model["model_id"], f"{ctx.prompt.text}\n\n" + FINAL_QA_PROMPT
                                               + "\n".join(legend) + "\n" + what
                                               + f"SHOT LIST:\n{json.dumps(shots, ensure_ascii=False)}",
                                               media, mock=mock, timeout=CHECK_TIMEOUT))
                break
            except ProviderError as e:
                if e.usage is not None:
                    ctx.usage.append(e.usage)
                if e.kind in ("auth", "permanent", "budget"):
                    raise
                err = str(e)
        if r is None:
            r = {"findings": [], "decision": "CONDITIONAL",
                 "summary": f"check failed - review manually ({err[:200]})"}
            ctx.warnings.append("final check failed twice - watch the video and review it manually")
        findings = []
        for i, f in enumerate(r.get("findings", []), 1):
            try:
                findings.append(coerce_finding(f, f"qa_final_{i}"))
            except Exception:  # noqa: BLE001
                ctx.warnings.append("dropped malformed finding")
        rep = QAReport(scope="final_video", target_id=ep, scores=r.get("scores", {}), findings=findings,
                       decision=r.get("decision", "CONDITIONAL") if r.get("decision") in ("PASS", "CONDITIONAL", "REJECT")
                       else "CONDITIONAL", summary=str(r.get("summary", "")))
        rep.decision = rep.enforced_decision()
        ctx.propose("qa_report", K.final_qa(ep), content=rep.model_dump())
        return ctx.result(f"Final QA: {rep.decision} ({len(findings)} finding(s))")


AGENTS: dict[str, Agent] = {a.id: a for a in (
    CreativeDirector(), StoryArchitect(), StoryQA(), CharacterDesigner(), EnvironmentDesigner(),
    StoryboardDirector(), VisualArtist(), AnimationDirector(), VoiceDirector(), SoundDesigner(),
    ContinuitySupervisor(), ExecutiveEditor(), Renderer(), FinalQA())}
