# Kids cartoon asset repo

**Studio (UI):** `./studio/start.sh` opens the step-by-step director app in your browser (Idea → Script → Cast → Storyboard → Voices → Music → Animate → Edit & render). Every button shows its cost first.


Single source of truth for the channel: locked characters, locations, scripts, audio and the pipeline.

- `locations/<id>/location.yaml` + `plate_v1.png` reusable backgrounds
- `episodes/<id>/episode.yaml` (Studio format: scenes → shots with camera, move, transition, dialogue native/dub)
- `bible/style.yaml` global art style + narrator voice
- `characters/<id>/character.yaml` locked description + voice; `sheet_v1.png` approved model sheet (never regenerated; change = new `sheet_v2.png`)
- `episodes/<id>/script.yaml` shots, actions, dialogue timing; `keyframes/`, `clips/`, `audio/`, `music/`, `final/`
- `pipeline/toon.py` generator (Gemini API, v1beta), `ledger.csv` cost of every call

```
pip install google-genai pyyaml   # + ffmpeg
python3 pipeline/toon.py sheets            # skips frozen sheets
python3 pipeline/toon.py keyframes short01 --only s2 --force   # re-roll one shot
python3 pipeline/toon.py all short01
```
Videos (`*.mp4`) are git-ignored; keep them on disk/backup. Key lives in `.env` (git-ignored).

## Product and studio blueprint

The implementation-oriented product specification for the local-first multi-agent animation studio is here:

- [StoryForge AI — End-to-End Product & Technical Blueprint](docs/StoryForge_AI_End_to_End_Blueprint.md)
- [Sample UI mockups and architecture diagrams](docs/assets/)

The blueprint describes the project lifecycle, specialist agents, per-agent model selection, parallel DAG orchestration, proposal/commit approvals, dependency invalidation, final editorial QA, local-first macOS architecture, data model, reliability controls and delivery roadmap. The diagrams are illustrative design mockups, not screenshots of a finished app.
