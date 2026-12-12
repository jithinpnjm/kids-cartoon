"""Agent framework (blueprint 5): agents are configuration + a narrow `run`, never direct writers.

An agent declares its input contract (pydantic), the committed artifacts it needs (`requires`), the
capability its model must have, and a cost estimate. `run(ctx)` reads committed inputs from the
context, calls the provider through the context (which meters usage), and *proposes* outputs.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, ClassVar

from pydantic import BaseModel

from ..contracts import AgentResult, ArtifactRef, ProposedArtifact
from ..prompts import Prompt
from ..providers.base import Media, Provider, Usage

if TYPE_CHECKING:  # pragma: no cover
    from ..studio import Studio

PRIORITY = {"interactive": 30, "stage": 20, "qa": 10, "housekeeping": 0}


class Need(BaseModel):
    key: str
    required: bool = True


class Blocked(Exception):
    def __init__(self, reason: str, missing: list[str] | None = None):
        super().__init__(reason)
        self.missing = missing or []


@dataclass
class Output:
    artifact_type: str
    logical_key: str
    working_key: str | None
    content: Any = None
    media: Media | None = None
    based_on: list[str] = field(default_factory=list)   # logical keys of inputs


@dataclass
class Ctx:
    studio: "Studio"
    agent: "Agent"
    payload: BaseModel
    model: dict
    provider: Provider
    prompt: Prompt
    inputs: dict[str, dict]                    # logical key -> committed current version (with content)
    execution_id: str
    usage: list[Usage] = field(default_factory=list)
    outputs: list[Output] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)

    # ---- inputs
    def content(self, key: str, default=None):
        v = self.inputs.get(key)
        return v["content"] if v and v.get("content") is not None else default

    def media(self, key: str) -> Media | None:
        v = self.inputs.get(key)
        if not v or not v.get("blob_key"):
            return None
        return Media(self.studio.store.read_bytes(v["id"]), "." + v["blob_key"].rsplit(".", 1)[-1], v["mime"])

    # ---- provider calls (metered)
    def _m(self, res):
        out, u = res
        self.usage.append(u)
        return out

    def json(self, user: str, mock) -> dict:
        return self._m(self.provider.generate_json(self.model["model_id"], self.prompt.text, user, mock=mock))

    def image(self, prompt: str, refs: list[Media], **kw) -> Media:
        return self._m(self.provider.generate_image(self.model["model_id"], prompt, refs, **kw))

    def video(self, prompt: str, refs: list[Media], **kw) -> Media:
        return self._m(self.provider.generate_video(self.model["model_id"], prompt, refs, **kw))

    def speak(self, text: str, voice: str, style: str) -> Media:
        return self._m(self.provider.speak(self.model["model_id"], text, voice, style))

    def music(self, prompt: str) -> Media:
        return self._m(self.provider.music(self.model["model_id"], prompt))

    def review(self, prompt: str, media: list[Media], mock) -> dict:
        return self._m(self.provider.review(self.model["model_id"], f"{self.prompt.text}\n\n{prompt}", media, mock=mock))

    # ---- outputs
    def propose(self, artifact_type: str, keys: tuple[str, str | None], *, content=None, media: Media | None = None,
                based_on: list[str] | None = None):
        self.outputs.append(Output(artifact_type, keys[0], keys[1], content, media,
                                   [k for k in (based_on if based_on is not None else list(self.inputs)) if k in self.inputs]))

    @property
    def cost(self) -> float:
        return round(sum(u.cost_usd for u in self.usage), 6)

    def result(self, summary: str, changed=None, preserved=None) -> AgentResult:
        arts = []
        for o in self.outputs:
            refs = [ArtifactRef(artifact_id=self.inputs[k]["artifact_id"], logical_key=k,
                                version=self.inputs[k]["version"], hash=self.inputs[k]["content_hash"])
                    for k in o.based_on]
            arts.append(ProposedArtifact(artifact_type=o.artifact_type, logical_key=o.logical_key,
                                         working_key=o.working_key, content=o.content, based_on=refs,
                                         file_outputs=[f"<{o.media.mime}>"] if o.media else []))
        return AgentResult(status="PROPOSED", summary=summary, proposed_artifacts=arts,
                           change_summary={"changed_fields": changed or [], "preserved_fields": preserved or []},
                           assumptions=self.assumptions, warnings=self.warnings,
                           usage={"calls": len(self.usage), "cost_usd": self.cost,
                                  "by_kind": {u.kind: u.units for u in self.usage}})


class Agent:
    id: ClassVar[str]
    name: ClassVar[str]
    capability: ClassVar[str]
    owns: ClassVar[str]
    must_not: ClassVar[str]
    priority: ClassVar[str] = "stage"
    Input: ClassVar[type[BaseModel]]

    def requires(self, p, studio: "Studio") -> list[Need]:
        return []

    def estimate(self, p, studio: "Studio", model: dict) -> float:
        return 0.0

    def run(self, ctx: Ctx) -> AgentResult:  # pragma: no cover - abstract
        raise NotImplementedError

    def describe(self) -> dict:
        return {"id": self.id, "name": self.name, "capability": self.capability, "owns": self.owns,
                "must_not": self.must_not, "priority": self.priority, "input_schema": self.Input.model_json_schema()}
