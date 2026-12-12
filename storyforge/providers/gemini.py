"""Gemini provider (Interactions API, api_version v1beta).

Request shapes are taken from studio/toonlib.py, which is proven against this account:
- TTS and Lyria are only served on v1beta.
- TTS style goes in a `speech_metadata` annotation; a "Say it in a ... way:" prefix gets read aloud.
- Video results arrive as a file URI that must be polled until ACTIVE, then downloaded.
Retries are NOT done here: the job queue owns retries so every paid attempt is recorded.
"""
from __future__ import annotations

import base64
import subprocess
import tempfile
import time
from pathlib import Path

from .base import Media, Provider, ProviderError, Usage


def _part(m: Media) -> dict:
    kind = m.mime.split("/")[0]
    return {"type": kind, "data": base64.b64encode(m.data).decode(), "mime_type": m.mime}


def _for_review(m: Media, edge: int = 1024) -> Media:
    """Reviews do not need 2K pixels: downscale stills (faster, ~4x fewer tokens, same judgement)."""
    if m.mime.startswith("video/") and len(m.data) > 1_500_000:
        return _small_video(m)
    if not m.mime.startswith("image/"):
        return m
    try:
        import io
        from PIL import Image
        im = Image.open(io.BytesIO(m.data))
        if max(im.size) <= edge:
            return m
        im.thumbnail((edge, edge))
        buf = io.BytesIO()
        im.convert("RGB").save(buf, "JPEG", quality=90)
        return Media(buf.getvalue(), ".jpg", "image/jpeg")
    except Exception:  # noqa: BLE001
        return m


def _small_video(m: Media) -> Media:
    """Inline request limits: send reviewers a 480p copy (picture and sound are still judged)."""
    import subprocess
    with tempfile.TemporaryDirectory() as td:
        src, out = Path(td) / f"in{m.suffix}", Path(td) / "review.mp4"
        src.write_bytes(m.data)
        r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-vf", "scale=-2:480", "-c:v",
                            "libx264", "-crf", "30", "-preset", "veryfast", "-c:a", "aac", "-b:a", "96k", str(out)])
        return Media(out.read_bytes(), ".mp4", "video/mp4") if r.returncode == 0 and out.exists() else m


def classify(e: Exception) -> str:
    s = str(e).upper()
    if "429" in s or "RESOURCE_EXHAUSTED" in s or "QUOTA" in s:
        return "quota"
    if "401" in s or "403" in s or "PERMISSION" in s or "API_KEY" in s:
        return "auth"
    if "SAFETY" in s or "BLOCKED" in s or "PROHIBITED" in s:
        return "safety"
    if "400" in s or "404" in s or "INVALID" in s or "NOT_FOUND" in s:
        return "permanent"
    return "transient"


class GeminiProvider(Provider):
    name = "google"

    def __init__(self, api_key: str, price, client=None, state_dir: Path | None = None):
        """price(model_id, kind, units, extra) -> USD. state_dir keeps the file ids of paid videos whose
        download failed, so the retry downloads them again for free instead of paying for a new one."""
        self._key = api_key
        self._price = price
        self._client = client
        self._pending = (Path(state_dir) / "pending_downloads.json") if state_dir else None

    # ---- paid-but-not-downloaded videos (provider files live ~48 h)
    def _pending_load(self) -> dict:
        import json
        try:
            return json.loads(self._pending.read_text()) if self._pending and self._pending.exists() else {}
        except Exception:  # noqa: BLE001
            return {}

    def _pending_save(self, d: dict):
        import json
        if self._pending:
            self._pending.parent.mkdir(parents=True, exist_ok=True)
            self._pending.write_text(json.dumps(d, indent=1))

    @property
    def client(self):
        if self._client is None:
            from google import genai
            from google.genai import types
            # 10 min per request: a hung call fails (and is retried) instead of holding a worker forever
            self._client = genai.Client(api_key=self._key,
                                        http_options=types.HttpOptions(api_version="v1beta", timeout=600_000))
        return self._client

    CALL_TIMEOUT = 480  # seconds; the SDK's own timeout does not cover every hang

    def _call(self, timeout: float | None = None, **kw):
        import concurrent.futures as cf
        limit = timeout or self.CALL_TIMEOUT
        ex = cf.ThreadPoolExecutor(1)
        fut = ex.submit(self.client.interactions.create, **kw)
        try:
            return fut.result(timeout=limit)
        except cf.TimeoutError:
            raise ProviderError(f"the provider did not answer within {limit:.0f}s", kind="transient") from None
        except ProviderError:
            raise
        except Exception as e:  # noqa: BLE001
            from ..secrets import redact
            raise ProviderError(redact(str(e), self._key)[:800], kind=classify(e)) from None
        finally:
            ex.shutdown(wait=False)

    def _usage(self, kind, model, units, extra=None, r=None):
        rid = getattr(r, "id", None) if r is not None else None
        extra = dict(extra or {})
        u = getattr(r, "usage", None) if r is not None else None
        if u is not None:  # token counts let token-priced models be metered exactly
            extra.setdefault("input_tokens", getattr(u, "total_input_tokens", 0) or 0)
            extra.setdefault("output_tokens", (getattr(u, "total_output_tokens", 0) or 0)
                             + (getattr(u, "total_thought_tokens", 0) or 0))
        return Usage(kind, units, self._price(model, kind, units, extra), model, rid, extra)

    # ---------------------------------------------------------------- text
    def generate_json(self, model, system, user, *, mock=None):
        import json
        import re
        r = self._call(model=model, input=f"{system}\n\n{user}")
        t = getattr(r, "output_text", None) or str(r)
        m = re.search(r"\{.*\}", t, re.S)
        if not m:
            raise ProviderError("model did not return JSON: " + t[:300], kind="schema")
        try:
            return json.loads(m.group(0)), self._usage("llm", model, 1, r=r)
        except json.JSONDecodeError as e:
            raise ProviderError(f"invalid JSON from model: {e}", kind="schema") from None

    # ---------------------------------------------------------------- image / video
    def generate_image(self, model, prompt, refs, *, aspect_ratio="16:9", size="2K"):
        inp = [*map(_part, refs), {"type": "text", "text": prompt}] if refs else prompt
        r = self._call(model=model, input=inp,
                       response_format={"type": "image", "aspect_ratio": aspect_ratio, "image_size": size})
        data = r.output_image.data
        return Media(base64.b64decode(data) if isinstance(data, str) else data, ".png", "image/png"), \
            self._usage("image", model, 1, r=r)

    def generate_video(self, model, prompt, refs, *, aspect_ratio="16:9", resolution="720p", seconds=5):
        import hashlib
        secs = int(round(seconds))
        h = hashlib.sha256(f"{model}|{prompt}|{aspect_ratio}|{resolution}|{secs}".encode())
        for m in refs:
            h.update(hashlib.sha256(m.data).digest())
        req_key = h.hexdigest()
        pend = self._pending_load()
        hit = pend.get(req_key)
        if hit and time.time() - hit["at"] < 46 * 3600:  # already paid for: just fetch the file again
            try:
                data = self._download(hit["uri"])
                pend.pop(req_key, None)
                self._pending_save(pend)
                return Media(data, ".mp4", "video/mp4"), Usage("video", secs, 0.0, model, hit["uri"],
                                                               {"recovered_download": True})
            except ProviderError:
                pass  # expired or gone: generate again
        r = self._call(model=model, input=[*map(_part, refs), {"type": "text", "text": prompt}],
                       response_format={"type": "video", "aspect_ratio": aspect_ratio, "resolution": resolution,
                                        "duration": f"{secs}s", "delivery": "uri"})
        v = r.output_video
        if getattr(v, "data", None):
            data = base64.b64decode(v.data) if isinstance(v.data, str) else v.data
        else:
            name = v.uri.split("/files/")[-1].split(":")[0].split("?")[0]
            for _ in range(120):
                f = self.client.files.get(name=f"files/{name}")
                st = getattr(f.state, "name", str(f.state))
                if st == "ACTIVE":
                    break
                if st == "FAILED":
                    raise ProviderError("video generation failed at the provider", kind="transient",
                                        usage=self._usage("video", model, secs, {"resolution": resolution}, r))
                time.sleep(5)
            # remember the paid file before downloading, so a failed download can be retried for free
            pend[req_key] = {"uri": v.uri, "at": time.time(), "model": model, "seconds": secs}
            self._pending_save(pend)
            try:
                data = self._download(v.uri)
            except Exception as e:  # noqa: BLE001  generated (and billed) but not downloaded: report the cost
                err = e if isinstance(e, ProviderError) else ProviderError(
                    f"video finished but the download failed ({type(e).__name__}: {str(e)[:200]}); "
                    "the retry fetches the same paid file", kind="transient")
                err.usage = self._usage("video", model, secs, {"resolution": resolution}, r)
                err.provider_request_id = v.uri
                raise err from None
            pend.pop(req_key, None)
            self._pending_save(pend)
        return Media(data, ".mp4", "video/mp4"), self._usage("video", model, secs, {"resolution": resolution}, r)

    def _download(self, uri: str) -> bytes:
        """files.download() writes to `destination` in newer google-genai and returns bytes in older ones."""
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "clip.mp4"
            try:
                got = self.client.files.download(file=uri, destination=str(out))
            except TypeError:
                got = self.client.files.download(file=uri)
            if out.exists() and out.stat().st_size:
                return out.read_bytes()
            if isinstance(got, (bytes, bytearray)) and got:
                return bytes(got)
        raise ProviderError("video finished but its file could not be downloaded", kind="transient")

    # ---------------------------------------------------------------- audio
    def speak(self, model, text, voice, style):
        r = self._call(model=model,
                       input=[{"type": "text", "text": text,
                               "annotations": [{"type": "speech_metadata", "style": style,
                                                "start_index": 0, "end_index": len(text)}]}],
                       response_format={"type": "audio"},
                       generation_config={"speech_config": [{"voice": voice}]})
        data = r.output_audio.data
        wav = base64.b64decode(data) if isinstance(data, str) else data
        wav, secs = _trim_wav(wav)
        return Media(wav, ".wav", "audio/wav"), self._usage("tts", model, round(secs, 1), r=r)

    def music(self, model, prompt):
        r = self._call(model=model, input=prompt)
        data = r.output_audio.data
        return Media(base64.b64decode(data) if isinstance(data, str) else data, ".mp3", "audio/mpeg"), \
            self._usage("music", model, 1, r=r)

    # ---------------------------------------------------------------- review
    def review(self, model, prompt, media, *, mock=None, timeout=None):
        return self.generate_json(model, prompt, "", mock=None) if not media else self._review(model, prompt, media, timeout)

    def _review(self, model, prompt, media, timeout=None):
        import json
        import re
        r = self._call(timeout=timeout, model=model,
                       input=[*(_part(_for_review(m)) for m in media), {"type": "text", "text": prompt}])
        t = getattr(r, "output_text", None) or ""
        m = re.search(r"\{.*\}", t, re.S)
        if not m:
            raise ProviderError("review did not return JSON: " + t[:300], kind="schema")
        return json.loads(m.group(0)), self._usage("qa", model, 1, r=r)

    def list_models(self):
        try:
            return [getattr(m, "name", "").split("/")[-1] for m in self.client.models.list()]
        except Exception as e:  # noqa: BLE001
            raise ProviderError(f"could not list models: {classify(e)}", kind=classify(e)) from None


def _trim_wav(wav: bytes) -> tuple[bytes, float]:
    """Trim leading/trailing silence with ffmpeg (as toonlib does); return bytes and duration."""
    with tempfile.TemporaryDirectory() as td:
        src, dst = Path(td) / "a.wav", Path(td) / "b.wav"
        src.write_bytes(wav)
        try:
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-af",
                            "silenceremove=start_periods=1:start_threshold=-45dB,areverse,"
                            "silenceremove=start_periods=1:start_threshold=-45dB,areverse", str(dst)],
                           check=True, timeout=60)
            out = dst.read_bytes()
            p = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                str(dst)], capture_output=True, text=True, timeout=30)
            return out, float(p.stdout.strip() or 0)
        except Exception:  # noqa: BLE001
            return wav, 0.0
