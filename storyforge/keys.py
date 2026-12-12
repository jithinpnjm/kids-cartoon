"""Logical keys and working (storage) keys for every artifact kind, in the existing repo layout."""


def character_spec(cid):
    return f"character.{cid}.spec", f"characters/{cid}/character.yaml"


def character_sheet(cid):
    return f"character.{cid}.sheet", f"characters/{cid}/sheet_v1.png"


def location_spec(lid):
    return f"location.{lid}.spec", f"locations/{lid}/location.yaml"


def location_plate(lid):
    return f"location.{lid}.plate", f"locations/{lid}/plate_v1.png"


def style():
    return "bible.style", "bible/style.yaml"


def brief(ep):
    return f"episode.{ep}.brief", f"episodes/{ep}/brief.yaml"


def script(ep):
    return f"episode.{ep}.script", f"episodes/{ep}/episode.yaml"


def storyboard(ep):
    return f"episode.{ep}.storyboard", f"episodes/{ep}/storyboard.yaml"


def story_qa(ep):
    return f"episode.{ep}.qa.story", f"episodes/{ep}/qa/story.json"


def continuity_qa(ep):
    return f"episode.{ep}.qa.continuity", f"episodes/{ep}/qa/continuity.json"


def timeline(ep):
    return f"episode.{ep}.timeline", f"episodes/{ep}/timeline.json"


def keyframe(ep, shot):
    return f"episode.{ep}.keyframes.{shot}.png", f"episodes/{ep}/keyframes/{shot}.png"


def clip(ep, shot):
    return f"episode.{ep}.clips.{shot}.mp4", f"episodes/{ep}/clips/{shot}.mp4"


def line(ep, shot, i, who):
    return f"episode.{ep}.audio.{shot}_{i}_{who}.wav", f"episodes/{ep}/audio/{shot}_{i}_{who}.wav"


def music(ep, cue):
    return f"episode.{ep}.music.{cue}.mp3", f"episodes/{ep}/music/{cue}.mp3"


def final(ep):
    return f"episode.{ep}.final.{ep}.mp4", f"episodes/{ep}/final/{ep}.mp4"


def subtitles(ep):
    return f"episode.{ep}.final.{ep}.srt", f"episodes/{ep}/final/{ep}.srt"


def final_qa(ep):
    return f"episode.{ep}.qa.final", f"episodes/{ep}/qa/final.json"
