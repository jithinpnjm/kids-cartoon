import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from storyforge.config import Settings  # noqa: E402
from storyforge.providers.mock import tiny_png, tiny_wav  # noqa: E402
from storyforge.studio import Studio  # noqa: E402


def w(p: Path, data):
    p.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, bytes):
        p.write_bytes(data)
    elif isinstance(data, str):
        p.write_text(data)
    else:
        p.write_text(yaml.safe_dump(data, sort_keys=False))


@pytest.fixture
def root(tmp_path, monkeypatch):
    """A miniature copy of the repo layout: bible, two characters, one location, one episode."""
    for k in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "STORYFORGE_DATABASE_URL", "STORYFORGE_ROOT"):
        monkeypatch.delenv(k, raising=False)
    r = tmp_path / "repo"
    w(r / "bible/style.yaml", {"style": "Cute 2D cartoon for toddlers, flat pastel colors.",
                               "narrator": {"voice": {"tts": "Sulafat", "style": "warm"}}})
    for cid, name in (("bobo", "Bobo"), ("max", "Max")):
        w(r / f"characters/{cid}/character.yaml", {"id": cid, "name": name, "desc": f"{name} is a friendly cartoon animal",
                                                    "voice": {"tts": "Puck", "style": "cheerful"}, "locked": True})
        w(r / f"characters/{cid}/sheet_v1.png", tiny_png(cid))
    w(r / "locations/garden/location.yaml", {"id": "garden", "desc": "a sunny garden with an apple tree"})
    w(r / "locations/garden/plate_v1.png", tiny_png("garden"))
    w(r / "episodes/ep00/episode.yaml", {
        "id": "ep00", "title": "Where is my bandana?", "target_seconds": 10, "aspect_ratio": "16:9", "resolution": "720p",
        "scenes": [{"id": "sc1", "location": "garden", "description": "Garden", "shots": [
            {"id": "sc1_sh1", "camera": "medium", "move": "static", "seconds": 5, "characters": ["bobo"],
             "action": "Bobo pats his neck.", "dialogue": [{"who": "bobo", "text": "Oh no!", "mode": "native"}]},
            {"id": "sc1_sh2", "camera": "close-up", "move": "static", "seconds": 5, "characters": ["max"],
             "action": "Max sniffs the grass.", "dialogue": [{"who": "max", "text": "Sniff sniff!", "mode": "native"}]}]}],
        "music": {"cues": [{"id": "m1", "prompt": "soft ukulele, no vocals"}]}})
    w(r / "episodes/ep00/keyframes/sc1_sh1.png", tiny_png("k1"))
    w(r / "episodes/ep00/keyframes/sc1_sh2.png", tiny_png("k2"))
    w(r / "episodes/ep00/audio/sc1_sh1_0_bobo.wav", tiny_wav("a1"))
    w(r / "ledger.csv", "time,kind,model,units,usd,asset\n")
    return r


@pytest.fixture
def studio(root):
    s = Studio(Settings(root=root, default_provider="mock"))
    s.use_mock_models()
    yield s
    s.db.dispose()


@pytest.fixture
def imported(studio):
    studio.import_repo()
    return studio
