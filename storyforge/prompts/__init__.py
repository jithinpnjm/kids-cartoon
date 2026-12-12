"""Versioned system prompts: storyforge/prompts/<agent_id>/v<N>.md. The highest N is active unless
an agent pins a version. Every execution records `<agent_id>@v<N>` and the sha256 of the exact text."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

DIR = Path(__file__).parent


@dataclass(frozen=True)
class Prompt:
    agent_id: str
    version: str      # "story_architect@v1"
    text: str
    sha256: str


def versions(agent_id: str) -> list[int]:
    d = DIR / agent_id
    return sorted(int(m.group(1)) for p in d.glob("v*.md") if (m := re.fullmatch(r"v(\d+)\.md", p.name)))


def load(agent_id: str, version: int | None = None) -> Prompt:
    vs = versions(agent_id)
    if not vs:
        raise FileNotFoundError(f"no prompt files for agent {agent_id} in {DIR / agent_id}")
    n = version or vs[-1]
    text = (DIR / agent_id / f"v{n}.md").read_text()
    return Prompt(agent_id, f"{agent_id}@v{n}", text, hashlib.sha256(text.encode()).hexdigest())
