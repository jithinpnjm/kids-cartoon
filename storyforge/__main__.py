"""StoryForge CLI.

  python -m storyforge import            # register the repo's existing assets as committed v1
  python -m storyforge sync              # turn edits made by the legacy Studio into proposals
  python -m storyforge status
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


def main(argv=None):
    ap = argparse.ArgumentParser(prog="storyforge")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for c in ("import", "sync", "status", "worker", "drain", "agents", "openapi"):
        sub.add_parser(c)
    sv = sub.add_parser("serve")
    sv.add_argument("--host")
    sv.add_argument("--port", type=int)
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
    elif a.cmd == "serve":
        import uvicorn
        from .runtime import create_app
        from .runtime.app import token_for
        host, port = a.host or s.settings.api_host, a.port or s.settings.api_port
        print(f"StoryForge API on http://{host}:{port}  (token: {s.settings.state_dir / 'runtime.token'})",
              file=sys.stderr)
        token_for(s)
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
