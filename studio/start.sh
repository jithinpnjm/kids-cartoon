#!/usr/bin/env bash
# Sunny Pets Studio launcher (macOS). First run creates a venv.
set -e
cd "$(dirname "$0")/.."
command -v ffmpeg >/dev/null || { echo "Install ffmpeg first: brew install ffmpeg"; exit 1; }
[ -d .venv ] || python3 -m venv .venv
. .venv/bin/activate
pip install -q -r studio/requirements.txt
exec streamlit run studio/app.py --server.headless false
