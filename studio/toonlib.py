"""toonlib: the generation engine behind Studio.

Every generator is a single, explicit, cached step. Nothing runs unless the
director presses a button, and every button shows its estimated cost first.
"""
from __future__ import annotations

import base64
import csv
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

import yaml

ROOT = Path(os.environ.get("TOON_ROOT", Path(__file__).resolve().parent.parent))

MODELS = {
    "llm": os.environ.get("TOON_LLM_MODEL", "gemini-3.8-flash"),
    "image": os.environ.get("TOON_IMAGE_MODEL", "gemini-nano-banana-3"),
    "video": os.environ.get("TOON_VIDEO_MODEL", "gemini-omni-flash-preview"),
    "tts": os.environ.get("TOON_TTS_MODEL", "gemini-3.8-flash-tts"),
    "music": os.environ.get("TOON_MUSIC_MODEL", "lyria-3-clip-preview"),
    "song": os.environ.get("TOON_SONG_MODEL", "lyria-3.5"),
}
# USD list prices, Dec 2026 (Gemini API paid tier). Used for estimates + ledger.
PRICE = {
    "llm_call": 0.01,
    "image": 0.0504,
    "video_per_s": {"360p": 0.023, "720p": 0.07, "1080p": 0.104},
    "tts_per_s": 9.0 / 1e6 * 25,
    "music": {"lyria-3-clip-preview": 0.04, "lyria-3.5": 0.08},
}
USD_TO_EUR = 0.92
MONTHLY_BUDGET_EUR = float(os.environ.get("TOON_BUDGET_EUR", 500))

CAMERAS = ["wide", "medium", "close-up", "extreme close-up", "over-the-shoulder", "low angle", "high angle"]
MOVES = ["static", "slow push-in", "pull back", "pan left", "pan right", "tracking (follow)", "orbit", "tilt up"]
TRANSITIONS = ["cut", "continue", "dissolve"]
VOICES = ["Zephyr", "Puck", "Charon", "Kore", "Fenrir", "Leda", "Orus", "Aoede", "Callirrhoe", "Autonoe",
          "Enceladus", "Iapetus", "Umbriel", "Algieba", "Despina", "Erinome", "Algenib", "Rasalgethi",
          "Laomedeia", "Achernar", "Alnilam", "Schedar", "Gacrux", "Pulcherrima", "Achird",
          "Zubenelgenubi", "Vindemiatrix", "Sadachbia", "Sadaltager", "Sulafat"]


# ------------------------------------------------------------------ basics
def load_env():
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_client = None


def client():
    global _client
    if _client is None:
        load_env()
        key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        if not key:
            raise RuntimeError("GEMINI_API_KEY missing: put it in .env at the repo root")
        from google import genai
        from google.genai import types
        # TTS and Lyria are only served on v1beta (Dec 2026).
        _client = genai.Client(api_key=key, http_options=types.HttpOptions(api_version="v1beta"))
    return _client


def ry(p: Path, default=None):
    return yaml.safe_load(p.read_text()) if p.exists() else default


def wy(p: Path, data):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=100))


def b64img(p: Path):
    mime = "image/png" if p.suffix.lower() == ".png" else "image/jpeg"
    return {"type": "image", "data": base64.b64encode(p.read_bytes()).decode(), "mime_type": mime}


def txt(t):
    return {"type": "text", "text": t}


def save_b64(data, out: Path):
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(base64.b64decode(data) if isinstance(data, str) else data)
    return out


def call(**kw):
    last = None
    for i in range(3):
        try:
            return client().interactions.create(**kw)
        except Exception as e:  # noqa: BLE001
            last = e
            m = str(e)
            if any(s in m for s in ("400", "403", "404", "INVALID", "PERMISSION")):
                break
            time.sleep(4 * (i + 1))
    raise last


def backup(p: Path):
    """Keep the previous take when regenerating (takes/ folder next to it)."""
    if p.exists():
        d = p.parent / "takes"
        d.mkdir(exist_ok=True)
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        shutil.copy2(p, d / f"{p.stem}_{stamp}{p.suffix}")


# ------------------------------------------------------------------ costs
def ledger(kind, model, units, usd, asset):
    f = ROOT / "ledger.csv"
    new = not f.exists()
    with f.open("a", newline="") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(["time", "kind", "model", "units", "usd", "asset"])
        w.writerow([dt.datetime.now().isoformat(timespec="seconds"), kind, model, units, f"{usd:.4f}",
                    str(asset)])


def ledger_rows():
    f = ROOT / "ledger.csv"
    if not f.exists():
        return []
    with f.open() as fh:
        return list(csv.DictReader(fh))


def month_spend_usd():
    m = dt.date.today().strftime("%Y-%m")
    return sum(float(r["usd"]) for r in ledger_rows() if r["time"].startswith(m))


def episode_spend_usd(ep):
    return sum(float(r["usd"]) for r in ledger_rows() if f"episodes/{ep}/" in r["asset"])


def est(kind, seconds=0, resolution="720p", model=None):
    if kind == "image":
        return PRICE["image"]
    if kind == "video":
        return seconds * PRICE["video_per_s"].get(resolution, 0.07)
    if kind == "tts":
        return max(seconds, 3) * PRICE["tts_per_s"]
    if kind == "music":
        return PRICE["music"].get(model or MODELS["music"], 0.08)
    if kind == "llm":
        return PRICE["llm_call"]
    return 0.0


# ------------------------------------------------------------------ bible
def style():
    return (ry(ROOT / "bible/style.yaml", {}) or {}).get("style", "").strip()


def narrator_voice():
    return (ry(ROOT / "bible/style.yaml", {}) or {}).get("narrator", {}).get(
        "voice", {"tts": "Sulafat", "style": "warm gentle storyteller"})


def characters():
    out = {}
    for d in sorted((ROOT / "characters").glob("*/character.yaml")):
        out[d.parent.name] = ry(d)
    return out


def char_sheet(cid) -> Path | None:
    s = sorted((ROOT / f"characters/{cid}").glob("sheet_v*.png"))
    return s[-1] if s else None


def save_character(cid, data):
    wy(ROOT / f"characters/{cid}/character.yaml", data)


def locations():
    out = {}
    for d in sorted((ROOT / "locations").glob("*/location.yaml")):
        out[d.parent.name] = ry(d)
    return out


def loc_plate(lid) -> Path | None:
    s = sorted((ROOT / f"locations/{lid}").glob("plate_v*.png"))
    return s[-1] if s else None


def save_location(lid, data):
    wy(ROOT / f"locations/{lid}/location.yaml", data)


def gen_sheet(cid):
    c = characters()[cid]
    if c.get("locked"):
        raise RuntimeError(f"{c['name']} is locked; unlock to make a new sheet version")
    n = len(list((ROOT / f"characters/{cid}").glob("sheet_v*.png"))) + 1
    out = ROOT / f"characters/{cid}/sheet_v{n}.png"
    prompt = (f"Character model sheet for an animated series. {style()}\n"
              f"Character: {c['name']}, {c['desc'].strip()}.\n"
              "Plain white background: full body turnaround (front, three-quarter, side, back) on top, six "
              "facial expressions below (happy, laughing, surprised, sad, sleepy, curious), plus two mouth "
              "shapes while talking. Same proportions, colors and outfit in every view. No text.")
    r = call(model=MODELS["image"], input=prompt,
             response_format={"type": "image", "aspect_ratio": "16:9", "image_size": "2K"})
    save_b64(r.output_image.data, out)
    ledger("image", MODELS["image"], 1, PRICE["image"], out.relative_to(ROOT))
    return out


def gen_plate(lid):
    l = locations()[lid]
    n = len(list((ROOT / f"locations/{lid}").glob("plate_v*.png"))) + 1
    out = ROOT / f"locations/{lid}/plate_v{n}.png"
    prompt = (f"Background plate for an animated series, no characters. {style()}\n"
              f"Location: {l['desc'].strip()}. Wide establishing view, eye level, lots of space to move.")
    r = call(model=MODELS["image"], input=prompt,
             response_format={"type": "image", "aspect_ratio": "16:9", "image_size": "2K"})
    save_b64(r.output_image.data, out)
    ledger("image", MODELS["image"], 1, PRICE["image"], out.relative_to(ROOT))
    return out


def voice_preview(voice, vstyle, text="Hello friends! Let's play together!"):
    out = ROOT / f".cache/voice_{voice}.wav"
    out.parent.mkdir(exist_ok=True)
    _tts(text, voice, vstyle, out)
    return out


# ------------------------------------------------------------------ episodes
def ep_dir(ep):
    return ROOT / "episodes" / ep


def episodes():
    return sorted(p.parent.name for p in (ROOT / "episodes").glob("*/episode.yaml"))


def load_ep(ep):
    return ry(ep_dir(ep) / "episode.yaml")


def save_ep(ep, data):
    wy(ep_dir(ep) / "episode.yaml", data)


def new_ep(ep_id, title):
    d = ep_dir(ep_id)
    for s in ["keyframes", "clips", "audio", "music", "final"]:
        (d / s).mkdir(parents=True, exist_ok=True)
    data = {"id": ep_id, "title": title, "logline": "", "idea": "", "lesson": "", "target_seconds": 180,
            "aspect_ratio": "16:9", "resolution": "720p", "notes": [], "scenes": [],
            "music": {"cues": []}}
    save_ep(ep_id, data)
    return data


def all_shots(e):
    for sc in e.get("scenes", []):
        for sh in sc.get("shots", []):
            yield sc, sh


def find_shot(e, shot_id):
    for sc, sh in all_shots(e):
        if sh["id"] == shot_id:
            return sc, sh
    raise KeyError(shot_id)


def prev_shot(e, shot_id):
    prev = None
    for sc, sh in all_shots(e):
        if sh["id"] == shot_id:
            return prev
        prev = (sc, sh)
    return None


def asset(ep, kind, shot_id, i=None, who=None):
    d = ep_dir(ep)
    return {
        "keyframe": d / f"keyframes/{shot_id}.png",
        "clip": d / f"clips/{shot_id}.mp4",
        "lastframe": d / f"keyframes/{shot_id}_last.png",
        "line": d / f"audio/{shot_id}_{i}_{who}.wav",
    }[kind]


def episode_runtime(e):
    return sum(float(sh.get("seconds", 5)) for _, sh in all_shots(e))


def episode_estimate(e):
    shots = list(all_shots(e))
    res = e.get("resolution", "720p")
    v = sum(est("video", float(sh.get("seconds", 5)), res) for _, sh in shots)
    k = len(shots) * est("image")
    m = len(e.get("music", {}).get("cues", [])) * est("music")
    t = sum(est("tts", 3) for _, sh in shots for _ in sh.get("dialogue", []))
    return {"keyframes": k, "clips": v, "voices": t, "music": m, "total_once": k + v + t + m}


# ------------------------------------------------------------------ script (LLM)
SCRIPT_SCHEMA_HINT = """Return ONLY JSON:
{"logline": str, "lesson": str,
 "scenes": [{"id": "sc1", "location": "<location id>", "description": str,
   "shots": [{"id": "sc1_sh1", "camera": one of CAMERAS, "move": one of MOVES, "seconds": 3-8,
     "transition": "cut"|"continue"|"dissolve", "characters": [character ids],
     "action": "what visibly happens, concrete and animatable",
     "dialogue": [{"who": character id or "narrator", "text": short line, "mode": "native"|"dub"}],
     "sfx": "short sound note"}]}],
 "music": {"cues": [{"id": "m1", "prompt": "instrumental music description", "from": shot id, "to": shot id}]}}"""


def _llm_json(prompt):
    r = call(model=MODELS["llm"], input=prompt)
    t = r.output_text if hasattr(r, "output_text") else str(r)
    m = re.search(r"\{.*\}", t, re.S)
    if not m:
        raise RuntimeError("model did not return JSON:\n" + t[:500])
    ledger("llm", MODELS["llm"], 1, PRICE["llm_call"], "script")
    return json.loads(m.group(0))


def _director_brief(e):
    cast = "\n".join(f"- {cid}: {c['name']}, {c['desc'].strip()}" for cid, c in characters().items())
    locs = "\n".join(f"- {lid}: {l['desc'].strip()}" for lid, l in locations().items()) or "- (none yet)"
    notes = "\n".join(f"- {n['text']}" for n in e.get("notes", []))
    return f"""You are the script writer for a preschool (ages 2-5) 2D cartoon series. The DIRECTOR decides;
you follow the director's idea and notes exactly and do not invent major plot points they did not ask for.

Series cast (use only these ids):
{cast}
Locations (use these ids; you may propose a new id if the director's idea needs it):
{locs}

Episode title: {e.get('title')}
Director's idea: {e.get('idea')}
Lesson: {e.get('lesson')}
Target length: about {e.get('target_seconds', 180)} seconds
Director's notes (most recent last, latest wins):
{notes or '- none'}

Film grammar rules (lively, continuous, like top preschool cartoons):
- Shots of 3-6 s; vary camera size every shot (wide -> medium -> close-up on the speaker).
- Characters TALK on screen: most shots have a short line from a visible character, in close-up or medium.
- Use camera moves (tracking, push-in, pan) and characters moving through space; cut on action.
- Use "continue" when the next shot directly continues the previous motion in the same place.
- Change location at least once for episodes over 60 s; open each new location with a wide shot.
- Short, simple sentences (max 8 words), repetition, warm humor. No danger, no scary moments.
- Dialogue mode "native" = character speaks on camera (lip-synced). "dub" = narrator or off-screen voice.
{SCRIPT_SCHEMA_HINT.replace('CAMERAS', str(CAMERAS)).replace('MOVES', str(MOVES))}"""


def draft_script(ep):
    e = load_ep(ep)
    data = _llm_json(_director_brief(e) + "\n\nWrite the full shot list now.")
    _merge_script(e, data)
    save_ep(ep, e)
    return e


def revise_script(ep, instruction):
    e = load_ep(ep)
    cur = json.dumps({"scenes": e.get("scenes", []), "music": e.get("music", {})}, ensure_ascii=False)
    data = _llm_json(_director_brief(e) + f"\n\nCurrent script JSON:\n{cur}\n\nApply ONLY this change and keep "
                     f"everything else identical (same ids where unchanged):\n{instruction}")
    _merge_script(e, data)
    save_ep(ep, e)
    return e


def _merge_script(e, data):
    for k in ("logline", "lesson"):
        if data.get(k) and not e.get(k):
            e[k] = data[k]
    e["scenes"] = data.get("scenes", e.get("scenes", []))
    if data.get("music"):
        e["music"] = data["music"]
    for sc in e["scenes"]:
        for sh in sc.get("shots", []):
            sh.setdefault("transition", "cut")
            sh.setdefault("dialogue", [])
            sh.setdefault("approved", {"keyframe": False, "clip": False})


# ------------------------------------------------------------------ generation per shot
def _shot_text(e, sc, sh):
    cs = characters()
    names = ", ".join(cs[c]["name"] for c in sh.get("characters", []) if c in cs) or "no characters"
    talk = ""
    for d in sh.get("dialogue", []):
        if d.get("mode", "native") == "native" and d["who"] in cs:
            talk += f' {cs[d["who"]]["name"]} looks at the others and talks, saying: "{d["text"]}".'
    return names, talk


def gen_keyframe(ep, shot_id):
    e = load_ep(ep)
    sc, sh = find_shot(e, shot_id)
    out = asset(ep, "keyframe", shot_id)
    cs = characters()
    parts, legend = [], []
    # continue = start from the previous clip's last frame for seamless flow
    p = prev_shot(e, shot_id)
    if sh.get("transition") == "continue" and p:
        lf = last_frame(ep, p[1]["id"])
        if lf:
            parts.append(b64img(lf)); legend.append(f"<IMAGE_REF_{len(legend)}> is the previous frame; continue from it")
    for cid in sh.get("characters", [])[:4]:
        s = char_sheet(cid)
        if s:
            parts.append(b64img(s)); legend.append(f"<IMAGE_REF_{len(legend)}> is the model sheet of {cs[cid]['name']}")
    plate = loc_plate(sc.get("location", "")) if sc.get("location") else None
    if plate:
        parts.append(b64img(plate)); legend.append(f"<IMAGE_REF_{len(legend)}> is the location background")
    names, talk = _shot_text(e, sc, sh)
    prompt = (f"{'; '.join(legend)}.\nOne frame from the episode. {style()}\n"
              f"Camera: {sh.get('camera', 'medium')} shot. Characters in frame: {names}; each must match their "
              "model sheet exactly (species, colors, proportions, outfit). No extra characters, no text.\n"
              f"Scene: {sc.get('description', '')}\nShot: {sh['action']}{talk}")
    r = call(model=MODELS["image"], input=[*parts, txt(prompt)],
             response_format={"type": "image", "aspect_ratio": e.get("aspect_ratio", "16:9"), "image_size": "2K"})
    backup(out)
    save_b64(r.output_image.data, out)
    ledger("image", MODELS["image"], 1, PRICE["image"], out.relative_to(ROOT))
    sh.setdefault("approved", {})["keyframe"] = False
    save_ep(ep, e)
    return out


def gen_clip(ep, shot_id):
    e = load_ep(ep)
    sc, sh = find_shot(e, shot_id)
    kf = asset(ep, "keyframe", shot_id)
    if not kf.exists():
        raise RuntimeError("make and approve the keyframe first")
    cs = characters()
    parts = [b64img(kf)]
    legend = ["<IMAGE_REF_0> is the exact first frame"]
    for cid in sh.get("characters", [])[:3]:
        s = char_sheet(cid)
        if s:
            parts.append(b64img(s)); legend.append(f"<IMAGE_REF_{len(legend)}> is the model sheet of {cs[cid]['name']}")
    names, _ = _shot_text(e, sc, sh)
    speech = []
    for d in sh.get("dialogue", []):
        if d.get("mode", "native") == "native" and d["who"] in cs:
            v = cs[d["who"]].get("voice", {})
            speech.append(f'{cs[d["who"]]["name"]} speaks on camera with clear lip-sync, in a '
                          f'{v.get("style", "cheerful")} voice, saying exactly: "{d["text"]}"')
    audio = (" ".join(speech) + ". Besides that, only soft ambient sound and small foley. No music."
             if speech else "Audio: soft ambient sound and small foley only. No speech, no music.")
    prompt = (f"{'; '.join(legend)}.\nAnimate this shot starting exactly from <IMAGE_REF_0>. {style()}\n"
              f"Camera: {sh.get('camera')} shot, camera move: {sh.get('move', 'static')}.\n"
              f"Action: {sh['action']}\n{audio}\n"
              "Lively, expressive cartoon acting: body motion, gestures, facial expressions, characters move "
              "through the space. Keep every character exactly on model. No text on screen.")
    out = asset(ep, "clip", shot_id)
    res = e.get("resolution", "720p")
    secs = int(round(float(sh.get("seconds", 5))))
    r = call(model=MODELS["video"], input=[*parts, txt(prompt)],
             response_format={"type": "video", "aspect_ratio": e.get("aspect_ratio", "16:9"),
                              "resolution": res, "duration": f"{secs}s", "delivery": "uri"})
    backup(out)
    _fetch_video(r, out)
    ledger("video", MODELS["video"], secs, est("video", secs, res), out.relative_to(ROOT))
    lf = asset(ep, "lastframe", shot_id)
    if lf.exists():
        lf.unlink()
    sh.setdefault("approved", {})["clip"] = False
    save_ep(ep, e)
    return out


def _fetch_video(r, out: Path):
    v = r.output_video
    out.parent.mkdir(parents=True, exist_ok=True)
    if getattr(v, "data", None):
        save_b64(v.data, out); return
    uri = v.uri
    name = uri.split("/files/")[-1].split(":")[0].split("?")[0]
    for _ in range(120):
        f = client().files.get(name=f"files/{name}")
        st = getattr(f.state, "name", str(f.state))
        if st == "ACTIVE":
            break
        if st == "FAILED":
            raise RuntimeError("video generation failed")
        time.sleep(5)
    client().files.download(file=uri, destination=str(out))


def last_frame(ep, shot_id):
    clip = asset(ep, "clip", shot_id)
    out = asset(ep, "lastframe", shot_id)
    if not clip.exists():
        return None
    if not out.exists():
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-sseof", "-0.1", "-i", str(clip),
                        "-frames:v", "1", "-update", "1", str(out)], check=True)
    return out


def _tts(text, voice, vstyle, out: Path):
    r = call(model=MODELS["tts"],
             input=[{"type": "text", "text": text,
                     "annotations": [{"type": "speech_metadata", "style": vstyle,
                                      "start_index": 0, "end_index": len(text)}]}],
             response_format={"type": "audio"},
             generation_config={"speech_config": [{"voice": voice}]})
    backup(out)
    save_b64(r.output_audio.data, out)
    _trim(out)
    secs = probe(out)
    ledger("tts", MODELS["tts"], round(secs, 1), secs * PRICE["tts_per_s"], out.relative_to(ROOT))
    return out


def gen_line(ep, shot_id, i):
    e = load_ep(ep)
    _, sh = find_shot(e, shot_id)
    d = sh["dialogue"][i]
    v = narrator_voice() if d["who"] == "narrator" else characters()[d["who"]].get("voice", {})
    return _tts(d["text"], v.get("tts", "Puck"), v.get("style", "cheerful"), asset(ep, "line", shot_id, i, d["who"]))


def gen_music(ep, cue_id):
    e = load_ep(ep)
    cue = next(c for c in e["music"]["cues"] if c["id"] == cue_id)
    model = cue.get("model", MODELS["music"])
    out = ep_dir(ep) / f"music/{cue_id}.mp3"
    r = call(model=model, input=cue["prompt"])
    backup(out)
    save_b64(r.output_audio.data, out)
    ledger("music", model, 1, est("music", model=model), out.relative_to(ROOT))
    return out


# ------------------------------------------------------------------ audio/video utils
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


def _trim(p: Path):
    tmp = p.with_suffix(".trim.wav")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(p), "-af",
                    "silenceremove=start_periods=1:start_threshold=-45dB,areverse,"
                    "silenceremove=start_periods=1:start_threshold=-45dB,areverse", str(tmp)], check=True)
    tmp.replace(p)


# ------------------------------------------------------------------ edit & render
def render(ep, preview=False):
    """Cut the approved (or available) clips into one film.

    cut/continue = hard cut; dissolve = 0.4 s cross-fade. Native-dialogue shots keep the clip's own
    audio at full level; other shots keep ambient at 35% plus dubbed lines. Music cues are ducked
    under all speech. Output: final/<id>.mp4 (or preview.mp4 at 360p).
    """
    e = load_ep(ep)
    d = ep_dir(ep)
    tmp = d / "final/_tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    w, h = (640, 360) if preview else (1280, 720)
    segs, timeline, t = [], [], 0.0
    for sc, sh in all_shots(e):
        clip = asset(ep, "clip", sh["id"])
        src = clip if clip.exists() else asset(ep, "keyframe", sh["id"])
        if not src.exists():
            continue
        dur = float(sh.get("seconds", 5))
        native = any(x.get("mode", "native") == "native" for x in sh.get("dialogue", []))
        seg = tmp / f"{sh['id']}.mp4"
        vf = (f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,fps=30,"
              "tpad=stop_mode=clone:stop_duration=5")
        cmd = ["ffmpeg", "-y", "-loglevel", "error"]
        if src.suffix == ".png":
            cmd += ["-loop", "1", "-i", str(src)]
        else:
            cmd += ["-i", str(src)]
        if src.suffix == ".png" or not has_audio(src):
            cmd += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-map", "0:v", "-map", "1:a"]
            af = "anull"
        else:
            af = "volume=1.0" if native else "volume=0.35"
        cmd += ["-t", f"{dur}", "-vf", vf, "-af", f"{af},aresample=48000,apad", "-c:v", "libx264", "-preset",
                "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000", "-ac", "2", str(seg)]
        subprocess.run(cmd, check=True)
        segs.append((seg, dur, sh.get("transition", "cut")))
        for i, dl in enumerate(sh.get("dialogue", [])):
            mode = dl.get("mode", "native")
            if mode == "dub" or not clip.exists():
                p = asset(ep, "line", sh["id"], i, dl["who"])
                if p.exists():
                    timeline.append((t + float(dl.get("at", 0.3)), p))
        timeline_marker = (sh["id"], t)
        t += dur
    if not segs:
        raise RuntimeError("nothing to render yet")
    # join with xfade where requested
    joined = tmp / "joined.mp4"
    if all(s[2] != "dissolve" for s in segs[1:]):
        (tmp / "list.txt").write_text("".join(f"file '{s[0].name}'\n" for s in segs))
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i",
                        str(tmp / "list.txt"), "-c", "copy", str(joined)], check=True)
        total = sum(s[1] for s in segs)
    else:
        inputs, fc, off = [], [], 0.0
        for s in segs:
            inputs += ["-i", str(s[0])]
        vlast, alast, acc = "[0:v]", "[0:a]", segs[0][1]
        for k in range(1, len(segs)):
            xd = 0.4 if segs[k][2] == "dissolve" else 0.04
            off = acc - xd
            fc.append(f"{vlast}[{k}:v]xfade=transition=fade:duration={xd}:offset={off:.3f}[v{k}]")
            fc.append(f"{alast}[{k}:a]acrossfade=d={xd}[a{k}]")
            vlast, alast = f"[v{k}]", f"[a{k}]"
            acc = off + segs[k][1]
        total = acc
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", ";".join(fc),
                        "-map", vlast, "-map", alast, "-c:v", "libx264", "-preset", "veryfast",
                        "-pix_fmt", "yuv420p", "-c:a", "aac", str(joined)], check=True)
    # music cue positions
    starts, acc = {}, 0.0
    for _, sh in all_shots(e):
        starts[sh["id"]] = acc
        acc += float(sh.get("seconds", 5))
    inputs, fc, mix, idx = ["-i", str(joined)], [], ["[0:a]"], 1
    vl = []
    for at, p in timeline:
        inputs += ["-i", str(p)]
        ms = int(at * 1000)
        fc.append(f"[{idx}:a]aresample=48000,aformat=channel_layouts=stereo,adelay={ms}|{ms},volume=1.6[d{idx}]")
        vl.append(f"[d{idx}]"); idx += 1
    if vl:
        fc.append(f"{''.join(vl)}amix=inputs={len(vl)}:normalize=0[dub]")
        mix.append("[dub]")
    ml = []
    for cue in e.get("music", {}).get("cues", []):
        p = d / f"music/{cue['id']}.mp3"
        if not p.exists():
            continue
        st = starts.get(cue.get("from"), 0.0)
        en = starts.get(cue.get("to"), total)
        if cue.get("to") in starts:
            _, tsh = find_shot(e, cue["to"])
            en += float(tsh.get("seconds", 5))
        ln = max(1.0, min(en, total) - st)
        inputs += ["-stream_loop", "-1", "-i", str(p)]
        ms = int(st * 1000)
        fc.append(f"[{idx}:a]atrim=0:{ln:.2f},aresample=48000,aformat=channel_layouts=stereo,"
                  f"volume={cue.get('volume', 0.28)},afade=t=in:d=0.5,afade=t=out:st={max(0, ln - 1.5):.2f}:d=1.5,"
                  f"adelay={ms}|{ms}[m{idx}]")
        ml.append(f"[m{idx}]"); idx += 1
    if ml:
        fc.append(f"{''.join(ml)}amix=inputs={len(ml)}:normalize=0[mus]")
        # duck music under everything spoken (clip audio + dubs)
        fc.append(f"{''.join(mix)}amix=inputs={len(mix)}:normalize=0,asplit=2[spk][sc]")
        fc.append("[mus][sc]sidechaincompress=threshold=0.02:ratio=8:attack=15:release=350[musd]")
        fc.append("[spk][musd]amix=inputs=2:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[aout]")
    else:
        fc.append(f"{''.join(mix)}amix=inputs={len(mix)}:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[aout]")
    out = d / "final" / ("preview.mp4" if preview else f"{ep}.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", ";".join(fc),
                    "-map", "0:v", "-map", "[aout]", "-t", f"{total:.2f}", "-c:v", "libx264",
                    "-crf", "28" if preview else "18", "-preset", "veryfast" if preview else "medium",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)],
                   check=True)
    shutil.rmtree(tmp, ignore_errors=True)
    if not preview:
        _write_srt(e, ep, out.with_suffix(".srt"))
    return out


def _write_srt(e, ep, path):
    def ts(s):
        h, r = divmod(s, 3600); m, r = divmod(r, 60)
        return f"{int(h):02}:{int(m):02}:{int(r):02},{int(round((r % 1) * 1000)) % 1000:03}"
    n, t = 0, 0.0
    with path.open("w") as fh:
        for _, sh in all_shots(e):
            for i, dl in enumerate(sh.get("dialogue", [])):
                p = asset(ep, "line", sh["id"], i, dl["who"])
                st = t + float(dl.get("at", 0.3))
                en = st + (probe(p) if p.exists() else 1.8)
                n += 1
                fh.write(f"{n}\n{ts(st)} --> {ts(en)}\n{dl['text']}\n\n")
            t += float(sh.get("seconds", 5))


def qa_clip(ep, shot_id):
    """AI check of a clip: transcript, lip-sync and glitches. Saved next to the clip."""
    e = load_ep(ep)
    _, sh = find_shot(e, shot_id)
    clip = asset(ep, "clip", shot_id)
    want = "; ".join(f'{d["who"]}: "{d["text"]}"' for d in sh.get("dialogue", []) if d.get("mode", "native") == "native")
    names = ", ".join(characters()[c]["name"] for c in sh.get("characters", []) if c in characters())
    v = {"type": "video", "data": base64.b64encode(clip.read_bytes()).decode(), "mime_type": "video/mp4"}
    q = (f"QA for a preschool cartoon clip. Expected characters: {names}. Expected lines: {want or 'none'}.\n"
         "Answer in 4 short lines: 1) transcript with speaker, 2) lines correct? 3) lip-sync ok? "
         "4) glitches (extra limbs, morphing, off-model colors, text). End with VERDICT: PASS or FIX.")
    r = call(model=os.environ.get("TOON_QA_MODEL", "gemini-3.5-flash"), input=[v, txt(q)])
    ledger("qa", "gemini-3.5-flash", 1, 0.005, clip.relative_to(ROOT))
    out = clip.with_suffix(".qa.txt")
    out.write_text(r.output_text)
    return out
