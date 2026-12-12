#!/bin/zsh
# Double-click in Finder to open the StoryForge studio (API + worker) in your browser.
cd "$(dirname "$0")" || exit 1
PY="${STORYFORGE_PYTHON:-python3}"
if [ ! -f web/dist/index.html ]; then
  echo "Building the web studio (first run)..."
  (cd web && npm install --no-audit --no-fund && npm run build) || exit 1
fi
exec "$PY" -m storyforge up
