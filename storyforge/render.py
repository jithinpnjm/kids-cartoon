"""FFmpeg composition: timeline -> final MP4 (+ SRT). Runs only in the worker (local or Cloud Run job).

Inputs are plain files in a scratch dir, so the same code works with any BlobStore.
- Video: each shot is a clip (or a still keyframe held for its duration), scaled/padded to the
  output size at 30 fps. cut/continue = hard cut, dissolve = 0.4 s cross-fade.
- Audio: clips with native dialogue keep their own audio at full level, others at 35 %; dubbed /
  fallback TTS lines are placed at their start time; music is faded, ducked under all speech
  (sidechain) and the mix is loudness-normalised to -14 LUFS (YouTube).
"""
from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

SIZES = {"360p": (640, 360), "480p": (854, 480), "720p": (1280, 720), "1080p": (1920, 1080)}


class RenderError(RuntimeError):
    pass


@dataclass
class Segment:
    source: Path               # .mp4 clip or .png still
    duration: float
    transition: str = "cut"
    native_audio: bool = True  # clip audio carries the dialogue -> keep at full level
    clip_volume: float | None = None  # override (e.g. 0.1 under a dubbed line that replaces clip speech)


@dataclass
class Placed:
    path: Path
    start: float
    end: float | None = None   # music only
    volume: float = 1.0


@dataclass
class Plan:
    segments: list[Segment]
    dialogue: list[Placed] = field(default_factory=list)
    music: list[Placed] = field(default_factory=list)
    resolution: str = "720p"


def _run(cmd: list[str]):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RenderError(f"ffmpeg failed: {r.stderr.strip()[-800:]}")
    return r


def probe(p: Path) -> float:
    o = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                       capture_output=True, text=True).stdout.strip()
    try:
        return float(o)
    except ValueError:
        return 0.0


def has_audio(p: Path) -> bool:
    o = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
                        "-of", "csv=p=0", str(p)], capture_output=True, text=True).stdout.strip()
    return bool(o)


def render(plan: Plan, out: Path, work: Path, *, preview: bool = False) -> float:
    """Render `plan` to `out`; returns the duration in seconds."""
    if not shutil.which("ffmpeg"):
        raise RenderError("ffmpeg is not installed (brew install ffmpeg)")
    if not plan.segments:
        raise RenderError("nothing to render")
    work.mkdir(parents=True, exist_ok=True)
    w, h = SIZES["360p"] if preview else SIZES.get(plan.resolution, SIZES["720p"])
    segs = []
    for n, s in enumerate(plan.segments):
        seg = work / f"seg{n:03}.mp4"
        vf = (f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30,"
              "tpad=stop_mode=clone:stop_duration=10")
        still = s.source.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")
        cmd = ["ffmpeg", "-y", "-loglevel", "error"] + (["-loop", "1"] if still else []) + ["-i", str(s.source)]
        if still or not has_audio(s.source):
            cmd += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-map", "0:v", "-map", "1:a"]
            af = "anull"
        else:
            af = f"volume={s.clip_volume if s.clip_volume is not None else (1.0 if s.native_audio else 0.35)}"
        cmd += ["-t", f"{s.duration}", "-vf", vf, "-af", f"{af},aresample=48000,apad", "-c:v", "libx264",
                "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000", "-ac", "2", str(seg)]
        _run(cmd)
        segs.append((seg, s.duration, s.transition))

    joined = work / "joined.mp4"
    if all(t != "dissolve" for _, _, t in segs[1:]):
        (work / "list.txt").write_text("".join(f"file '{p.name}'\n" for p, _, _ in segs))
        _run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(work / "list.txt"),
              "-c", "copy", str(joined)])
        total = sum(d for _, d, _ in segs)
    else:
        inputs, fc = [], []
        for p, _, _ in segs:
            inputs += ["-i", str(p)]
        vlast, alast, acc = "[0:v]", "[0:a]", segs[0][1]
        for k in range(1, len(segs)):
            xd = 0.4 if segs[k][2] == "dissolve" else 0.04
            off = acc - xd
            fc += [f"{vlast}[{k}:v]xfade=transition=fade:duration={xd}:offset={off:.3f}[v{k}]",
                   f"{alast}[{k}:a]acrossfade=d={xd}[a{k}]"]
            vlast, alast, acc = f"[v{k}]", f"[a{k}]", off + segs[k][1]
        total = acc
        _run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", ";".join(fc), "-map", vlast,
              "-map", alast, "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac",
              str(joined)])

    inputs, fc, mix, idx = ["-i", str(joined)], [], ["[0:a]"], 1
    dl = []
    for d in plan.dialogue:
        inputs += ["-i", str(d.path)]
        ms = int(max(0.0, d.start) * 1000)
        fc.append(f"[{idx}:a]aresample=48000,aformat=channel_layouts=stereo,adelay={ms}|{ms},"
                  f"volume={1.6 * d.volume}[d{idx}]")
        dl.append(f"[d{idx}]")
        idx += 1
    if dl:
        fc.append(f"{''.join(dl)}amix=inputs={len(dl)}:normalize=0[dub]")
        mix.append("[dub]")
    ml = []
    for m in plan.music:
        st = max(0.0, m.start)
        ln = max(1.0, min(m.end if m.end else total, total) - st)
        inputs += ["-stream_loop", "-1", "-i", str(m.path)]
        ms = int(st * 1000)
        fc.append(f"[{idx}:a]atrim=0:{ln:.2f},aresample=48000,aformat=channel_layouts=stereo,volume={0.28 * m.volume},"
                  f"afade=t=in:d=0.5,afade=t=out:st={max(0, ln - 1.5):.2f}:d=1.5,adelay={ms}|{ms}[m{idx}]")
        ml.append(f"[m{idx}]")
        idx += 1
    norm = "loudnorm=I=-14:TP=-1.5:LRA=11"
    if ml:
        fc += [f"{''.join(ml)}amix=inputs={len(ml)}:normalize=0[mus]",
               f"{''.join(mix)}amix=inputs={len(mix)}:normalize=0,asplit=2[spk][sc]",
               "[mus][sc]sidechaincompress=threshold=0.02:ratio=8:attack=15:release=350[musd]",
               f"[spk][musd]amix=inputs=2:normalize=0,{norm}[aout]"]
    else:
        fc.append(f"{''.join(mix)}amix=inputs={len(mix)}:normalize=0,{norm}[aout]")
    out.parent.mkdir(parents=True, exist_ok=True)
    _run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", ";".join(fc), "-map", "0:v",
          "-map", "[aout]", "-t", f"{total:.2f}", "-c:v", "libx264", "-crf", "28" if preview else "18",
          "-preset", "veryfast" if preview else "medium", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
          "-ar", "48000", "-movflags", "+faststart", str(out)])
    return probe(out) or total


def srt(cues: list[tuple[float, float, str]]) -> str:
    def ts(s):
        ms = int(round(s * 1000))
        h, ms = divmod(ms, 3_600_000)
        m, ms = divmod(ms, 60_000)
        sec, ms = divmod(ms, 1000)
        return f"{h:02}:{m:02}:{sec:02},{ms:03}"
    return "".join(f"{n}\n{ts(a)} --> {ts(b)}\n{t}\n\n" for n, (a, b, t) in enumerate(cues, 1))
