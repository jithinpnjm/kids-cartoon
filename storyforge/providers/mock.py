"""Deterministic offline provider for tests and dry runs: zero cost, no network.

Outputs are tiny but valid PNG/WAV files (MP4/MP3 are placeholder bytes). A `fail_plan`
can inject errors, e.g. {"generate_image": ["transient", None]} fails the first call only.
"""
from __future__ import annotations

import hashlib
import io
import struct
import threading
import time
import wave
import zlib

from .base import Media, Provider, ProviderError, Usage


def tiny_png(seed: str, w: int = 16, h: int = 9) -> bytes:
    c = hashlib.sha256(seed.encode()).digest()
    row = b"\x00" + bytes(c[:3]) * w
    raw = row * h

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def tiny_mp4(seed: str, seconds: float = 1.0) -> bytes:
    """A real (tiny) H.264 clip when ffmpeg is installed, so the render path can be tested offline."""
    import shutil
    import subprocess
    import tempfile
    from pathlib import Path
    if not shutil.which("ffmpeg"):
        return b"MOCKMP4:" + hashlib.sha256(seed.encode()).hexdigest().encode()
    c = hashlib.sha256(seed.encode()).hexdigest()[:6]
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "m.mp4"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                        f"color=c=0x{c}:s=64x36:d={max(0.5, min(float(seconds), 2.0))}:r=10", "-f", "lavfi", "-i",
                        "sine=frequency=440:sample_rate=16000", "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", str(out)], check=True)
        return out.read_bytes()


def tiny_wav(seed: str, seconds: float = 0.5, rate: int = 8000) -> bytes:
    n = int(seconds * rate)
    v = hashlib.sha256(seed.encode()).digest()[0]
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(1)
        w.setframerate(rate)
        w.writeframes(bytes([(128 + (i * v) % 50) for i in range(n)]))
    return buf.getvalue()


class MockProvider(Provider):
    name = "mock"

    def __init__(self, fail_plan: dict | None = None, delay: float = 0.0):
        self.fail_plan = {k: list(v) for k, v in (fail_plan or {}).items()}
        self.delay = delay
        self.calls: list[tuple[str, str]] = []
        self._lock = threading.Lock()

    def _enter(self, op, model):
        with self._lock:
            self.calls.append((op, model))
            plan = self.fail_plan.get(op)
            kind = plan.pop(0) if plan else None
        if self.delay:
            time.sleep(self.delay)
        if kind:
            raise ProviderError(f"mock {kind} failure in {op}", kind=kind)

    def generate_json(self, model, system, user, *, mock=None):
        self._enter("generate_json", model)
        if mock is None:
            raise ProviderError("mock provider needs a mock() builder for JSON output", kind="permanent")
        return mock(), Usage("llm", 1, 0.0, model)

    def generate_image(self, model, prompt, refs, *, aspect_ratio="16:9", size="2K"):
        self._enter("generate_image", model)
        return Media(tiny_png(prompt), ".png", "image/png"), Usage("image", 1, 0.0, model)

    def generate_video(self, model, prompt, refs, *, aspect_ratio="16:9", resolution="720p", seconds=5):
        self._enter("generate_video", model)
        return Media(tiny_mp4(prompt, seconds), ".mp4", "video/mp4"), Usage("video", seconds, 0.0, model)

    def speak(self, model, text, voice, style):
        self._enter("speak", model)
        return Media(tiny_wav(f"{voice}:{text}"), ".wav", "audio/wav"), Usage("tts", 0.5, 0.0, model)

    def music(self, model, prompt):
        self._enter("music", model)
        return Media(tiny_wav(f"music:{prompt}", 2.0), ".mp3", "audio/mpeg"), Usage("music", 1, 0.0, model)

    def review(self, model, prompt, media, *, mock=None, timeout=None):
        self._enter("review", model)
        return (mock() if mock else {}), Usage("qa", 1, 0.0, model)

    def list_models(self):
        return ["mock-llm", "mock-image", "mock-video", "mock-tts", "mock-music"]
