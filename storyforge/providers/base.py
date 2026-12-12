"""Provider interface: one method per capability family. Agents never call SDKs directly."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


class ProviderError(RuntimeError):
    """kind: transient | quota | permanent | safety | schema | auth."""

    def __init__(self, message: str, kind: str = "transient", provider_request_id: str | None = None,
                 usage: "Usage | None" = None):
        super().__init__(message)
        self.kind = kind
        self.provider_request_id = provider_request_id
        self.usage = usage  # set when the provider already charged for work that was then lost

    @property
    def retryable(self) -> bool:
        return self.kind in ("transient", "quota")


@dataclass
class Usage:
    kind: str                    # llm | image | video | tts | music | qa
    units: float = 1.0           # calls, images, seconds of media
    cost_usd: float = 0.0
    model_id: str = ""
    request_id: str | None = None
    extra: dict = field(default_factory=dict)


@dataclass
class Media:
    data: bytes
    suffix: str                  # ".png", ".mp4", ".wav", ".mp3"
    mime: str


class Provider(ABC):
    name = "base"

    @abstractmethod
    def generate_json(self, model: str, system: str, user: str, *, mock=None) -> tuple[dict, Usage]: ...

    @abstractmethod
    def generate_image(self, model: str, prompt: str, refs: list[Media], *, aspect_ratio="16:9",
                       size="2K") -> tuple[Media, Usage]: ...

    @abstractmethod
    def generate_video(self, model: str, prompt: str, refs: list[Media], *, aspect_ratio="16:9",
                       resolution="720p", seconds=5) -> tuple[Media, Usage]: ...

    @abstractmethod
    def speak(self, model: str, text: str, voice: str, style: str) -> tuple[Media, Usage]: ...

    @abstractmethod
    def music(self, model: str, prompt: str) -> tuple[Media, Usage]: ...

    @abstractmethod
    def review(self, model: str, prompt: str, media: list[Media], *, mock=None,
               timeout: float | None = None) -> tuple[dict, Usage]: ...

    def list_models(self) -> list[str]:
        return []


class LocalProvider(Provider):
    """Tools that run on this machine (FFmpeg): no model calls, no cost."""
    name = "local"

    def _no(self, *a, **k):
        raise ProviderError("the local provider has no generative models", kind="permanent")
    generate_json = generate_image = generate_video = speak = music = review = _no
