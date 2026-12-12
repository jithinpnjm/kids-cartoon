#!/bin/zsh
# Double-click in Finder to open the StoryForge studio (API + worker) in your browser.
# Always runs from its own virtualenv (.venv-storyforge) so the Gemini SDK version is the one it was tested with.
cd "$(dirname "$0")" || exit 1
VENV=".venv-storyforge"
if [ -n "$STORYFORGE_PYTHON" ]; then
  PY="$STORYFORGE_PYTHON"
else
  if [ ! -x "$VENV/bin/python" ]; then
    echo "Creating $VENV (first run)..."
    python3 -m venv "$VENV" || exit 1
  fi
  PY="$VENV/bin/python"
  "$PY" -c "import fastapi, google.genai" 2>/dev/null || "$PY" -m pip install -q -r storyforge/requirements.txt || exit 1
fi
if [ ! -f web/dist/index.html ]; then
  echo "Building the web studio (first run)..."
  (cd web && npm install --no-audit --no-fund && npm run build) || exit 1
fi
exec "$PY" -m storyforge up
