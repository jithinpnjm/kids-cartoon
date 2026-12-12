"""StoryForge CLI.

  python -m storyforge import            # register the repo's existing assets as committed v1
  python -m storyforge sync              # turn edits made by the legacy Studio into proposals
  python -m storyforge status
  python -m storyforge up                # Mac: API + worker in one process, opens the studio in the browser
  python -m storyforge serve             # API on 127.0.0.1:8765 (token in .storyforge/runtime.token)
  python -m storyforge worker            # run jobs (separate process)
  python -m storyforge drain             # run queued jobs until idle, then exit
  python -m storyforge key set           # store GEMINI_API_KEY in the macOS Keychain
  python -m storyforge models discover   # verify model ids against the live API (free call)
  python -m storyforge agents            # agents, prompt versions, models
  python -m storyforge openapi > web/src/api/openapi.json
"""
from __future__ import annotations

import argparse
import getpass
import json
import logging
import sys


MIN_GENAI = (3, 9)


def check_sdk() -> None:
    """Warn loudly when the server runs on a google-genai older than the tested one (an old SDK once
    lost a paid clip: Files.download() had no `destination`)."""
    try:
        from importlib.metadata import version
        v = version("google-genai")
    except Exception:  # noqa: BLE001
        print("  WARNING: google-genai is not installed in this Python; run StoryForge.command "
              "(it uses .venv-storyforge)", file=sys.stderr)
        return
    nums = tuple(int(x) for x in v.split(".")[:2] if x.isdigit())
    if nums < MIN_GENAI:
        print(f"  WARNING: google-genai {v} is older than {'.'.join(map(str, MIN_GENAI))} ({sys.executable}). "
              "Start the studio with StoryForge.command, which uses .venv-storyforge.", file=sys.stderr)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="storyforge")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for c in ("import", "sync", "status", "worker", "drain", "agents", "openapi"):
        sub.add_parser(c)
    for name in ("serve", "up"):
        sv = sub.add_parser(name)
        sv.add_argument("--host")
        sv.add_argument("--port", type=int)
        if name == "up":
            sv.add_argument("--no-browser", action="store_true")
    k = sub.add_parser("key")
    k.add_argument("action", choices=["set", "source"])
    m = sub.add_parser("models")
    m.add_argument("action", choices=["list", "discover"])
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")

    from .studio import Studio
    s = Studio()
    out = None
    if a.cmd == "import":
        r = s.import_repo()
        out = {"created": len(r["created"]), "already_imported": r["skipped"]}
    elif a.cmd == "sync":
        out = [{"proposal": p["id"], "artifact": p["versions"][0]["logical_key"]} for p in s.sync()]
    elif a.cmd == "status":
        out = s.status()
    elif a.cmd == "agents":
        out = [{k: i[k] for k in ("id", "name", "capability", "model_id", "prompt_version", "model_error")}
               for i in (s.agent_info(x) for x in s.agents)]
    elif a.cmd == "worker":
        from .worker import Worker
        Worker(s).run_forever()
    elif a.cmd == "drain":
        from .worker import Worker
        Worker(s).run_until_idle(timeout=3600)
        out = s.queue.counts()
    elif a.cmd == "up":
        check_sdk()
        import threading
        import uvicorn
        import webbrowser
        from .runtime import create_app
        from .runtime.app import token_for
        from .worker import Worker
        host, port = a.host or s.settings.api_host, a.port or s.settings.api_port
        url = f"http://{host}:{port}/#token={token_for(s)}"
        w = Worker(Studio())  # its own Studio: the API and the worker never share provider state
        threading.Thread(target=w.run_forever, name="worker", daemon=True).start()
        if not (s.settings.root / "web/dist/index.html").exists():
            print("  web/dist is missing: run `cd web && npm install && npm run build`", file=sys.stderr)
        print(f"\n  StoryForge studio (API + worker): {url}\n  Press Ctrl+C to stop.\n", file=sys.stderr)
        if not a.no_browser:
            threading.Timer(1.5, lambda: webbrowser.open(url)).start()
        try:
            uvicorn.run(create_app(s), host=host, port=port, log_level="warning")
        finally:
            w.stop()
    elif a.cmd == "serve":
        check_sdk()
        import uvicorn
        from .runtime import create_app
        from .runtime.app import token_for
        host, port = a.host or s.settings.api_host, a.port or s.settings.api_port
        tok = token_for(s)
        print(f"\n  StoryForge studio: http://{host}:{port}/#token={tok}\n", file=sys.stderr)
        uvicorn.run(create_app(s), host=host, port=port, log_level="info")
    elif a.cmd == "key":
        from .secrets import GEMINI
        if a.action == "set":
            s.secrets.set(GEMINI, getpass.getpass("Gemini API key (input hidden): ").strip())
            out = {"stored_in": "keychain"}
        else:
            out = {"source": s.secrets.source(GEMINI)}
    elif a.cmd == "models":
        out = s.discover_models() if a.action == "discover" else s.models.list()
    elif a.cmd == "openapi":
        from .runtime import create_app
        out = create_app(s, token="openapi-export").openapi()
    if out is not None:
        print(json.dumps(out, indent=2, default=str))


if __name__ == "__main__":
    main()
