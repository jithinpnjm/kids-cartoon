"""Typed contracts (blueprint appendix B) and per-artifact content schemas.

Agent output that does not validate here can never be committed.
"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError


class Loose(BaseModel):
    model_config = ConfigDict(extra="allow")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ------------------------------------------------------------------ B1 common agent result
class ArtifactRef(Strict):
    artifact_id: str | None = None
    logical_key: str
    version: int
    hash: str


class ProposedArtifact(Strict):
    artifact_type: str
    logical_key: str
    working_key: str | None = None
    content: Any = None
    file_outputs: list[str] = Field(default_factory=list)  # absolute/temporary paths produced by the agent
    based_on: list[ArtifactRef] = Field(default_factory=list)


class Check(Strict):
    name: str
    passed: bool
    detail: str = ""


class Validation(Strict):
    passed: bool = True
    checks: list[Check] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


class ChangeSummary(Strict):
    changed_fields: list[str] = Field(default_factory=list)
    preserved_fields: list[str] = Field(default_factory=list)


class ImpactEstimate(Strict):
    stale_nodes: list[str] = Field(default_factory=list)
    estimated_cost: float | None = None


class AgentResult(Strict):
    status: Literal["PROPOSED", "BLOCKED", "FAILED"]
    summary: str
    proposed_artifacts: list[ProposedArtifact] = Field(default_factory=list)
    validation: Validation = Field(default_factory=Validation)
    change_summary: ChangeSummary = Field(default_factory=ChangeSummary)
    impact_estimate: ImpactEstimate = Field(default_factory=ImpactEstimate)
    assumptions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    checks: list[dict] = Field(default_factory=list)   # inline validator results (one per generated item)
    usage: dict = Field(default_factory=dict)
    # BLOCKED / FAILED details (blueprint appendix A failure policy)
    reason: str | None = None
    retryable: bool = False
    missing: list[str] = Field(default_factory=list)


# ------------------------------------------------------------------ B2 QA finding
class QAEvidence(Loose):
    timestamp_ms: int | None = None
    frame_ref: str | None = None


class QAFinding(Strict):
    finding_id: str
    scope: Literal["shot", "scene", "audio_clip", "timeline", "final_video"]
    target_id: str
    severity: Literal["critical", "major", "minor", "preference"]
    category: Literal["continuity", "visual", "motion", "audio", "safety", "technical", "story", "pacing"]
    description: str
    evidence: QAEvidence = Field(default_factory=QAEvidence)
    expected: str = ""
    observed: str = ""
    recommended_action: Literal["regenerate", "edit", "accept_with_waiver"] = "regenerate"
    blocks_release: bool = False


_CATS = ("continuity", "visual", "motion", "audio", "safety", "technical", "story", "pacing")


def coerce_finding(f: dict, fid: str, scope: str = "shot") -> "QAFinding":
    """Normalise a model-written finding (loose enums, extra keys, stringly fields) into a QAFinding."""
    f = dict(f or {})
    sev = str(f.get("severity", "minor")).lower()
    sev = {"high": "major", "medium": "major", "low": "minor", "blocker": "critical", "info": "preference"}.get(sev, sev)
    cat = str(f.get("category", "visual")).lower()
    alias = {"identity": "continuity", "drift": "continuity", "character": "continuity", "prop": "continuity",
             "wardrobe": "continuity", "script": "story", "hallucination": "story", "logic": "story",
             "dialogue": "story", "language": "story", "age": "story", "lesson": "story", "brief": "story",
             "clarity": "story", "text": "technical", "watermark": "technical", "runtime": "pacing"}
    cat = next((c for c in _CATS if c in cat), next((v for k, v in alias.items() if k in cat), "story"))
    act = str(f.get("recommended_action", "regenerate")).lower()
    act = "edit" if "edit" in act or "rewrite" in act else "accept_with_waiver" if "waive" in act or "accept" in act \
        else "regenerate"
    sc = f.get("scope") if f.get("scope") in ("shot", "scene", "audio_clip", "timeline", "final_video") else scope
    return QAFinding(finding_id=str(f.get("finding_id") or fid), scope=sc, target_id=str(f.get("target_id") or f.get("shot_id") or f.get("shot")
                                                                       or f.get("target") or f.get("id") or "?"),
                     severity=sev if sev in ("critical", "major", "minor", "preference") else "minor",
                     category=cat, description=str(f.get("description") or f.get("issue") or "")[:1000],
                     expected=str(f.get("expected") or "")[:500], observed=str(f.get("observed") or "")[:500],
                     recommended_action=act, blocks_release=bool(f.get("blocks_release")) or sev == "critical"
                     or cat == "safety")


RUBRIC = {  # blueprint 10.2; weights are configurable
    "story_fidelity": 0.15, "character_continuity": 0.15, "visual_quality": 0.15, "animation_quality": 0.15,
    "audio_dialogue": 0.15, "scene_continuity": 0.10, "pacing_edit": 0.10, "technical_integrity": 0.05,
}


class QAReport(Strict):
    scope: Literal["shot", "scene", "timeline", "final_video"]
    target_id: str
    scores: dict[str, float] = Field(default_factory=dict)  # rubric key -> 0..10
    findings: list[QAFinding] = Field(default_factory=list)
    decision: Literal["PASS", "CONDITIONAL", "REJECT"]
    summary: str = ""

    def weighted(self, weights: dict[str, float] = RUBRIC) -> float:
        tot = sum(weights.values())
        return round(sum(self.scores.get(k, 0) * w for k, w in weights.items()) / tot, 2)

    def enforced_decision(self) -> str:
        """A good average must not hide a critical defect (blueprint 10.2)."""
        if any(f.severity == "critical" or f.blocks_release for f in self.findings):
            return "REJECT"
        if self.decision == "PASS" and any(f.severity == "major" for f in self.findings):
            return "CONDITIONAL"
        return self.decision


# ------------------------------------------------------------------ B3 model selection request
class ModelSelectionRequest(Strict):
    required_capability: str
    input_modalities: list[str] = Field(default_factory=list)
    output_modalities: list[str] = Field(default_factory=list)
    constraints: dict = Field(default_factory=dict)
    preferred_provider: str | None = "google"
    preferred_model: str | None = None
    allow_preview: bool = True
    account_id: str = "default-gemini-profile"


# ------------------------------------------------------------------ content schemas
class Voice(Loose):
    tts: str
    style: str = "cheerful"


class CharacterSpec(Loose):
    id: str
    name: str
    desc: str = Field(min_length=10)
    voice: Voice | None = None
    locked: bool = False


class LocationSpec(Loose):
    id: str | None = None
    name: str | None = None
    desc: str = Field(min_length=10)


class StyleBible(Loose):
    style: str = Field(min_length=10)


class CreativeBrief(Strict):
    title: str = Field(min_length=1)
    idea: str = Field(min_length=10)
    lesson: str = ""
    audience_age: str = "2-6"
    target_seconds: int = Field(ge=15, le=900)
    tone: str = "warm, gentle, funny"
    characters: list[str] = Field(min_length=1)
    locations: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)


class Dialogue(Loose):
    who: str
    text: str = Field(min_length=1)
    mode: Literal["native", "dub"] = "native"


class Shot(Loose):
    id: str
    camera: str = "medium"
    move: str = "static"
    seconds: float = Field(gt=0, le=10)
    transition: Literal["cut", "continue", "dissolve"] = "cut"
    characters: list[str] = Field(default_factory=list)
    action: str = Field(min_length=3)
    dialogue: list[Dialogue] = Field(default_factory=list)
    sfx: str = ""


class Scene(Loose):
    id: str
    location: str | None = None
    description: str = ""
    shots: list[Shot] = Field(min_length=1)


class MusicCue(Loose):
    id: str
    prompt: str


class Music(Loose):
    cues: list[MusicCue] = Field(default_factory=list)


class EpisodeScript(Loose):
    """Studio format (episodes/<id>/episode.yaml)."""
    id: str
    title: str
    scenes: list[Scene] = Field(default_factory=list)
    music: Music = Field(default_factory=Music)

    def shot_ids(self) -> list[str]:
        return [sh.id for sc in self.scenes for sh in sc.shots]


class LegacyScript(Loose):
    """Old pipeline format (episodes/short01-*/script.yaml): flat shot list."""
    id: str
    title: str
    shots: list[dict]


class TimelineClip(Strict):
    shot_id: str
    video: ArtifactRef | None = None
    still: ArtifactRef | None = None
    start_s: float = Field(ge=0)
    duration_s: float = Field(gt=0)
    transition: Literal["cut", "continue", "dissolve"] = "cut"


class Timeline(Strict):
    episode_id: str
    clips: list[TimelineClip] = Field(min_length=1)
    audio: list[dict] = Field(default_factory=list)
    resolution: str = "1080p"
    aspect_ratio: str = "16:9"


CONTENT_SCHEMAS: dict[str, type[BaseModel]] = {
    "character_spec": CharacterSpec,
    "location_spec": LocationSpec,
    "style_bible": StyleBible,
    "creative_brief": CreativeBrief,
    "episode_script": EpisodeScript,
    "legacy_script": LegacyScript,
    "timeline": Timeline,
    "qa_report": QAReport,
}


def validate_content(artifact_type: str, content) -> str | None:
    """Return an error message, or None when valid (or when the type has no JSON schema)."""
    model = CONTENT_SCHEMAS.get(artifact_type)
    if model is None:
        return None
    try:
        model.model_validate(content)
    except ValidationError as e:
        return "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors()[:8])
    return None


class StoryboardShot(Strict):
    shot_id: str
    scene_id: str
    camera: str
    move: str = "static"
    framing: str = ""
    location: str | None = None
    characters: list[str] = Field(default_factory=list)
    keyframe_prompt: str = Field(min_length=5)
    continuity_notes: list[str] = Field(default_factory=list)
    animate: bool = True          # False = still/slide motion (cost control, blueprint 13.2)


class Storyboard(Strict):
    episode_id: str
    shots: list[StoryboardShot] = Field(min_length=1)


CONTENT_SCHEMAS["storyboard"] = Storyboard
