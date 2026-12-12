#!/usr/bin/env python3
"""toon: minimal cartoon episode pipeline on the Gemini API.

Layout (under PROJECT root):
  bible/style.yaml, bible/voices.yaml
  characters/<id>/character.yaml, sheet_v1.png (frozen once approved)
  locations/<id>/plate_v1.png
  episodes/<ep>/script.yaml, keyframes/, clips/, audio/, music/, final/
  ledger.csv

Commands:
  toon.py init                      create layout from pipeline/specs/*
  toon.py models                    list models the key can use
  toon.py sheets [--only bobo]      character sheets (skips frozen ones)
  toon.py plate <ep>                location plate for an episode
  toon.py keyframes <ep> [--only s1]
  toon.py clips <ep> [--only s1]
  toon.py voices <ep>
  toon.py music <ep>
  toon.py assemble <ep>
  toon.py all <ep>
Every generated asset is cached: delete a file (or pass --force) to regenerate.
"""
from __future__ import annotations

import argparse
import base64
import csv
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(os.environ.get("TOON_ROOT", Path(__file__).resolve().parent.parent))
SPECS = Path(__file__).resolve().parent / "specs"

MODELS = {
    "image": os.environ.get("TOON_IMAGE_MODEL", "gemini-nano-banana-3"),
    "video": os.environ.get("TOON_VIDEO_MODEL", "gemini-omni-flash-preview"),
    "tts": os.environ.get("TOON_TTS_MODEL", "gemini-3.8-flash-tts"),
    "music": os.environ.get("TOON_MUSIC_MODEL", "lyria-3-clip-preview"),
}
# Rough list prices (USD) for the ledger; Dec 2026.
PRICE = {
    "image": 0.0504,          # 2K image
    "video_per_s": {  # Omni Flash list price; preview assumed same
       "360p": 0.023, "720p": 0.07, "1080p": 0.104},
    "tts_per_s": 9.0 / 1e6 * 25,  # $9 / 1M audio tokens, 25 tok/s
    "music": {"lyria-3-clip-preview": 0.04, "lyria-3.5": 0.08},
}


# ---------------------------------------------------------------- helpers
def load_env():
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    if not os.environ.get("GEMINI_API_KEY") and not os.environ.get("GOOGLE_API_KEY"):
        sys.exit("GEMINI_API_KEY not found (put it in .env at project root)")


_client = None


def client():
    global _client
    if _client is None:
        load_env()
        from google import genai
        from google.genai import types
        # v1beta: TTS and Lyria are only served there (Dec 2026)
        _client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY") or os.environ["GOOGLE_API_KEY"],
                               http_options=types.HttpOptions(api_version="v1beta"))
    return _client


def y(path: Path):
    return yaml.safe_load(path.read_text())


def ledger(kind, model, units, usd, asset):
    f = ROOT / "ledger.csv"
    new = not f.exists()
    with f.open("a", newline="") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(["time", "kind", "model", "units", "usd", "asset"])
        w.writerow([dt.datetime.now().isoformat(timespec="seconds"), kind, model, units, f"{usd:.4f}", asset])
    print(f"  $ {usd:.3f}  {kind} {asset}")


def img_part(path: Path):
    mime = "image/png" if path.suffix == ".png" else "image/jpeg"
    return {"type": "image", "data": base64.b64encode(path.read_bytes()).decode(), "mime_type": mime}


def text_part(t: str):
    return {"type": "text", "text": t}


def call(retries=3, **kw):
    last = None
    for i in range(retries):
        try:
            return client().interactions.create(**kw)
        except Exception as e:  # noqa: BLE001
            last = e
            msg = str(e)
            print(f"  ! attempt {i+1}: {msg[:300]}")
            if any(s in msg for s in ("INVALID_ARGUMENT", "PERMISSION_DENIED", "400", "403", "404")):
                break
            time.sleep(5 * (i + 1))
    raise last


def save_b64(data, out: Path):
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(base64.b64decode(data) if isinstance(data, str) else data)
    return out


def style():
    return y(ROOT / "bible/style.yaml")["style"].strip()


def char(cid):
    return y(ROOT / f"characters/{cid}/character.yaml")


def sheet(cid) -> Path:
    d = ROOT / f"characters/{cid}"
    sheets = sorted(d.glob("sheet_v*.png"))
    if not sheets:
        sys.exit(f"no sheet for {cid}; run: toon.py sheets --only {cid}")
    return sheets[-1]


def ep_dir(ep):
    return ROOT / "episodes" / ep


def script(ep):
    return y(ep_dir(ep) / "script.yaml")


# ---------------------------------------------------------------- commands
def cmd_init(a):
    bible = y(SPECS / "bible.yaml")
    (ROOT / "bible").mkdir(parents=True, exist_ok=True)
    for sub in ["characters", "locations", "episodes", "music"]:
        (ROOT / sub).mkdir(exist_ok=True)
    sp = ROOT / "bible/style.yaml"
    if not sp.exists():
        sp.write_text(yaml.safe_dump({"style": bible["style"], "narrator": bible["narrator"]}, sort_keys=False, width=100))
    for cid, c in bible["characters"].items():
        d = ROOT / "characters" / cid
        (d / "refs").mkdir(parents=True, exist_ok=True)
        f = d / "character.yaml"
        if not f.exists():
            f.write_text(yaml.safe_dump({"id": cid, **c}, sort_keys=False, width=100))
    for spec in SPECS.glob("*.yaml"):
        if spec.name == "bible.yaml":
            continue
        s = y(spec)
        d = ep_dir(f"{s['id']}-{s['title'].lower().replace(' ', '-')}")
        for sub in ["keyframes", "clips", "audio", "music", "final"]:
            (d / sub).mkdir(parents=True, exist_ok=True)
        if not (d / "script.yaml").exists():
            shutil.copy(spec, d / "script.yaml")
    gi = ROOT / ".gitignore"
    if not gi.exists():
        gi.write_text(".env\n*.mp4\n*.wav\n*.mp3\n__pycache__/\n")
    print("layout ready under", ROOT)


def cmd_models(a):
    for m in client().models.list():
        n = m.name.split("/")[-1]
        if any(k in n for k in ("banana", "image", "omni", "veo", "tts", "lyria", "flash")):
            print(n)


def cmd_sheets(a):
    s = style()
    for d in sorted((ROOT / "characters").iterdir()):
        cid = d.name
        if a.only and cid not in a.only:
            continue
        out = d / "sheet_v1.png"
        if out.exists() and not a.force:
            print(f"= {cid}: frozen {out.name}")
            continue
        c = char(cid)
        prompt = (
            f"Character model sheet for an animated series. {s}\n"
            f"Character: {c['name']}, {c['desc'].strip()}.\n"
            "Layout on a plain white background: full body turnaround (front view, three-quarter view, "
            "side view, back view) in a row on top, and below it six facial expressions (happy, laughing, "
            "surprised, sad, sleepy, curious). Same proportions, colors and outfit in every view. "
            "Single character only, evenly lit, no text or labels."
        )
        print(f"> sheet {cid}")
        r = call(model=MODELS["image"], input=prompt,
                 response_format={"type": "image", "aspect_ratio": "16:9", "image_size": "2K"})
        save_b64(r.output_image.data, out)
        ledger("image", MODELS["image"], 1, PRICE["image"], str(out.relative_to(ROOT)))


def cmd_plate(a):
    sc = script(a.ep)
    out = ep_dir(a.ep) / "keyframes/plate.png"
    if out.exists() and not a.force:
        print("= plate exists"); return
    prompt = (f"Background plate for an animated series, no characters. {style()}\n"
              f"Location: {sc['location'].strip()}. Wide establishing view, eye level.")
    r = call(model=MODELS["image"], input=prompt,
             response_format={"type": "image", "aspect_ratio": sc["aspect_ratio"], "image_size": "2K"})
    save_b64(r.output_image.data, out)
    ledger("image", MODELS["image"], 1, PRICE["image"], str(out.relative_to(ROOT)))


def refs_for(chars):
    """Character sheets as refs; numbering matches <IMAGE_REF_n>."""
    parts, legend = [], []
    for i, cid in enumerate(chars):
        parts.append(img_part(sheet(cid)))
        legend.append(f"<IMAGE_REF_{i}> is the model sheet of {char(cid)['name']}")
    return parts, legend


def cmd_keyframes(a):
    sc = script(a.ep)
    plate = ep_dir(a.ep) / "keyframes/plate.png"
    for shot in sc["shots"]:
        if a.only and shot["id"] not in a.only:
            continue
        out = ep_dir(a.ep) / f"keyframes/{shot['id']}.png"
        if out.exists() and not a.force:
            print(f"= keyframe {shot['id']}"); continue
        parts, legend = refs_for(shot["characters"])
        n = len(parts)
        if plate.exists():
            parts.append(img_part(plate))
            legend.append(f"<IMAGE_REF_{n}> is the background location")
        names = ", ".join(char(c)["name"] for c in shot["characters"])
        prompt = (
            f"{'; '.join(legend)}.\nDraw one single frame from the episode. {style()}\n"
            f"Characters in frame: {names}. Each character must match their model sheet exactly: "
            "same species, colors, proportions, outfit and accessories. No extra characters.\n"
            f"Shot: {shot['keyframe'].strip()}"
        )
        print(f"> keyframe {shot['id']}")
        r = call(model=MODELS["image"], input=[*parts, text_part(prompt)],
                 response_format={"type": "image", "aspect_ratio": sc["aspect_ratio"], "image_size": "2K"})
        save_b64(r.output_image.data, out)
        ledger("image", MODELS["image"], 1, PRICE["image"], str(out.relative_to(ROOT)))


def cmd_clips(a):
    sc = script(a.ep)
    res = sc.get("resolution", "720p")
    for shot in sc["shots"]:
        if a.only and shot["id"] not in a.only:
            continue
        out = ep_dir(a.ep) / f"clips/{shot['id']}.mp4"
        if out.exists() and not a.force:
            print(f"= clip {shot['id']}"); continue
        kf = ep_dir(a.ep) / f"keyframes/{shot['id']}.png"
        parts = [img_part(kf)]
        legend = ["<IMAGE_REF_0> is the exact first frame of the shot"]
        for i, cid in enumerate(shot["characters"][:3], start=1):  # keep refs small
            parts.append(img_part(sheet(cid)))
            legend.append(f"<IMAGE_REF_{i}> is the model sheet of {char(cid)['name']}")
        prompt = (
            f"{'; '.join(legend)}.\nAnimate this shot starting exactly from <IMAGE_REF_0>. {style()}\n"
            f"Action: {shot['action'].strip()}\n"
            "Keep every character exactly on model as in the first frame and model sheets: same colors, "
            "proportions, outfits. Smooth gentle cartoon motion, calm pacing for toddlers. "
            "Audio: soft natural ambient sounds only (waves, light breeze, small foley). "
            "No speech, no dialogue, no singing, no music. No text on screen."
        )
        print(f"> clip {shot['id']} ({shot['seconds']}s, {res})")
        r = call(model=MODELS["video"], input=[*parts, text_part(prompt)],
                 response_format={"type": "video", "aspect_ratio": sc["aspect_ratio"], "resolution": res,
                                  "duration": f"{shot['seconds']}s", "delivery": "uri"})
        fetch_video(r, out)
        ledger("video", MODELS["video"], shot["seconds"], shot["seconds"] * PRICE["video_per_s"][res],
               str(out.relative_to(ROOT)))


def fetch_video(r, out: Path):
    v = r.output_video
    out.parent.mkdir(parents=True, exist_ok=True)
    if getattr(v, "data", None):
        save_b64(v.data, out); return
    uri = v.uri
    name = uri.split("/files/")[-1].split(":")[0].split("?")[0]
    for _ in range(120):
        f = client().files.get(name=f"files/{name}")
        state = getattr(f.state, "name", str(f.state))
        if state == "ACTIVE":
            break
        if state == "FAILED":
            raise RuntimeError(f"video file failed: {name}")
        time.sleep(5)
    client().files.download(file=uri, destination=str(out))


def cmd_voices(a):
    sc = script(a.ep)
    st = y(ROOT / "bible/style.yaml")
    for shot in sc["shots"]:
        for i, ln in enumerate(shot.get("lines", [])):
            out = ep_dir(a.ep) / f"audio/{shot['id']}_{i}_{ln['who']}.wav"
            if out.exists() and not a.force:
                print(f"= {out.name}"); continue
            v = st["narrator"]["voice"] if ln["who"] == "narrator" else char(ln["who"])["voice"]
            print(f"> voice {out.name}")
            r = call(model=MODELS["tts"],
                     input=[{"type": "text", "text": ln["text"],
                             "annotations": [{"type": "speech_metadata", "style": v["style"],
                                              "start_index": 0, "end_index": len(ln["text"])}]}],
                     response_format={"type": "audio"},
                     generation_config={"speech_config": [{"voice": v["tts"]}]})
            save_b64(r.output_audio.data, out)
            trim_silence(out)
            secs = probe_seconds(out)
            ledger("tts", MODELS["tts"], round(secs, 1), secs * PRICE["tts_per_s"], str(out.relative_to(ROOT)))


def cmd_music(a):
    sc = script(a.ep)
    out = ep_dir(a.ep) / "music/bed.mp3"
    if out.exists() and not a.force:
        print("= music"); return
    print("> music")
    r = call(model=MODELS["music"], input=sc["music"]["prompt"])
    save_b64(r.output_audio.data, out)
    ledger("music", MODELS["music"], 1, PRICE["music"].get(MODELS["music"], 0.08), str(out.relative_to(ROOT)))


def trim_silence(p: Path):
    tmp = p.with_suffix(".trim.wav")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(p), "-af",
                    "silenceremove=start_periods=1:start_threshold=-45dB,areverse,"
                    "silenceremove=start_periods=1:start_threshold=-45dB,areverse", str(tmp)], check=True)
    tmp.replace(p)


def probe_seconds(p: Path) -> float:
    o = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                       capture_output=True, text=True).stdout.strip()
    return float(o or 0)


def has_audio(p: Path) -> bool:
    o = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
                        "-of", "csv=p=0", str(p)], capture_output=True, text=True).stdout.strip()
    return bool(o)


def cmd_assemble(a):
    sc = script(a.ep)
    d = ep_dir(a.ep)
    tmp = d / "final/_tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    # 1) normalize each clip to the shot length, 1280x720@30, with an ambient track
    segs, t0, vo = [], 0.0, []
    for shot in sc["shots"]:
        src = d / f"clips/{shot['id']}.mp4"
        dur = float(shot["seconds"])
        seg = tmp / f"{shot['id']}.mp4"
        amb = ["-af", "volume=0.35"] if has_audio(src) else []
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(src)]
        if not amb:
            cmd += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
        cmd += ["-t", f"{dur}", "-vf", "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2,fps=30,tpad=stop_mode=clone:stop_duration=3",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000", "-ac", "2"]
        cmd += amb if amb else ["-shortest", "-map", "0:v", "-map", "1:a"]
        cmd += [str(seg)]
        subprocess.run(cmd, check=True)
        segs.append(seg)
        for i, ln in enumerate(shot.get("lines", [])):
            vo.append((t0 + float(ln["at"]), d / f"audio/{shot['id']}_{i}_{ln['who']}.wav"))
        t0 += dur
    lst = tmp / "list.txt"
    lst.write_text("".join(f"file '{s.name}'\n" for s in segs))
    joined = tmp / "joined.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-c", "copy", str(joined)], check=True)
    total = t0
    # 2) mix: ambient (from clips) + music bed (ducked under voices) + voices
    inputs = ["-i", str(joined)]
    music = d / "music/bed.mp3"
    fc, mix = [], ["[0:a]"]
    idx = 1
    if music.exists():
        inputs += ["-stream_loop", "-1", "-i", str(music)]
        mi = idx; idx += 1
    vlabels = []
    for t, p in vo:
        if not p.exists():
            print(f"  ! missing voice {p.name}"); continue
        inputs += ["-i", str(p)]
        ms = int(t * 1000)
        fc.append(f"[{idx}:a]aresample=48000,aformat=channel_layouts=stereo,adelay={ms}|{ms},volume=1.6[v{idx}]")
        vlabels.append(f"[v{idx}]"); idx += 1
    if vlabels:
        fc.append(f"{''.join(vlabels)}amix=inputs={len(vlabels)}:normalize=0,asplit=2[vo][vsc]")
    if music.exists():
        fc.append(f"[{mi}:a]atrim=0:{total},aresample=48000,volume=0.30,afade=t=out:st={total-2}:d=2[mus]")
        if vlabels:
            fc.append("[mus][vsc]sidechaincompress=threshold=0.03:ratio=6:attack=20:release=400[musd]")
            mix.append("[musd]")
        else:
            mix.append("[mus]")
    if vlabels:
        mix.append("[vo]")
    fc.append(f"{''.join(mix)}amix=inputs={len(mix)}:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[aout]")
    out = d / "final" / f"{sc['id']}.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", ";".join(fc),
                    "-map", "0:v", "-map", "[aout]", "-t", f"{total}",
                    "-vf", f"fade=t=in:st=0:d=0.5,fade=t=out:st={total-0.8}:d=0.8",
                    "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                    "-movflags", "+faststart", str(out)], check=True)
    # 3) subtitles
    srt = out.with_suffix(".srt")
    with srt.open("w") as fh:
        n = 0
        for shot_t, (t, p) in zip(range(len(vo)), vo):
            pass
        t0 = 0.0
        for shot in sc["shots"]:
            for i, ln in enumerate(shot.get("lines", [])):
                p = d / f"audio/{shot['id']}_{i}_{ln['who']}.wav"
                st_ = t0 + float(ln["at"]); en = st_ + (probe_seconds(p) if p.exists() else 2.0)
                n += 1
                fh.write(f"{n}\n{_ts(st_)} --> {_ts(en)}\n{ln['text']}\n\n")
            t0 += float(shot["seconds"])
    print("final:", out, f"({probe_seconds(out):.1f}s)")


def _ts(s):
    h, r = divmod(s, 3600); m, r = divmod(r, 60)
    return f"{int(h):02}:{int(m):02}:{int(r):02},{int((r % 1) * 1000):03}"


def cmd_all(a):
    for f in (cmd_sheets, cmd_plate, cmd_keyframes, cmd_clips, cmd_voices, cmd_music, cmd_assemble):
        f(a)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("cmd")
    p.add_argument("ep", nargs="?")
    p.add_argument("--only", nargs="*")
    p.add_argument("--force", action="store_true")
    a = p.parse_args()
    if a.ep and not (ROOT / "episodes" / a.ep).exists():
        m = [x.name for x in (ROOT / "episodes").glob(f"{a.ep}*")]
        if len(m) == 1:
            a.ep = m[0]
    globals()[f"cmd_{a.cmd}"](a)


if __name__ == "__main__":
    main()
