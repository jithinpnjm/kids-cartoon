"""StoryForge runtime API (FastAPI). Stateless: all state is in the database and blob store, and all
generation runs in the worker process. The web UI uses only this API (typed client from /openapi.json).

Security (blueprint 11.2, 13.3): binds to 127.0.0.1 by default; every route except /health needs the
session token (`Authorization: Bearer <token>`); provider keys never appear in any response; media is
served only through short-lived signed URLs for keys that belong to a registered artifact version.
"""
from __future__ import annotations

import hmac
import os
import secrets as pysecrets
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from .. import __version__
from ..proposals import CommitError
from ..queue import QueueError
from ..registry import ModelError
from ..storage import sign, verify_signature
from ..studio import Studio


# ------------------------------------------------------------------ schemas (typed client for the web UI)
class Open(BaseModel):
    model_config = ConfigDict(extra="allow")


class Health(BaseModel):
    ok: bool
    version: str


class VersionOut(Open):
    id: str
    version: int
    status: str
    content_hash: str
    mime: str | None = None
    url: str | None = None
    content: Any = None


class ArtifactOut(Open):
    id: str
    logical_key: str
    type: str
    stale: bool
    stale_reason: str | None = None
    current: VersionOut | None = None


class ProposalOut(Open):
    id: str
    status: str
    summary: str
    agent_id: str | None = None
    impact: dict
    versions: list[dict]
    result: dict


class JobOut(Open):
    id: str
    agent_id: str
    status: str
    payload: dict
    estimated_cost_usd: float
    attempt: int
    error: dict | None = None
    proposal_id: str | None = None


class SubmitIn(BaseModel):
    agent_id: str
    payload: dict
    depends_on: list[str] = Field(default_factory=list)
    confirm_cost: bool = False
    rerun: bool = False


class EstimateIn(BaseModel):
    agent_id: str
    payload: dict


class ApproveIn(BaseModel):
    hashes: list[str]
    reviewer: str = "director"
    comment: str = ""


class RejectIn(BaseModel):
    reviewer: str = "director"
    comment: str = ""


class ModelChoiceIn(BaseModel):
    model_id: str | None


# ------------------------------------------------------------------ app
def token_for(studio: Studio) -> str:
    t = os.environ.get("STORYFORGE_API_TOKEN")
    if t:
        return t
    f = studio.settings.state_dir / "runtime.token"
    if not f.exists():
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(pysecrets.token_urlsafe(32))
        f.chmod(0o600)
    return f.read_text().strip()


def create_app(studio: Studio | None = None, token: str | None = None) -> FastAPI:
    s = studio or Studio()
    tok = token or token_for(s)
    media_secret = hmac.new(tok.encode(), b"media-url", "sha256").digest()
    app = FastAPI(title="StoryForge Runtime", version=__version__,
                  description="Local-first multi-agent animation studio API")
    origins = os.environ.get("STORYFORGE_CORS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["*"], allow_headers=["*"])
    app.state.studio = s
    api = APIRouter(prefix="/api")

    def auth(authorization: str | None = Header(default=None), x_storyforge_token: str | None = Header(default=None)):
        given = x_storyforge_token or (authorization or "").removeprefix("Bearer ").strip()
        if not given or not hmac.compare_digest(given, tok):
            raise HTTPException(401, "missing or invalid session token")

    A = [Depends(auth)]

    def url(key: str | None) -> str | None:
        if not key:
            return None
        exp, sig = sign(media_secret, key, ttl=3600)
        return f"/api/media/{key}?exp={exp}&sig={sig}"

    def vout(v: dict | None, with_content=True) -> dict | None:
        if not v:
            return None
        out = {k: v.get(k) for k in ("id", "version", "status", "content_hash", "mime", "agent_id", "model_id",
                                     "prompt_version", "cost_usd", "created_at", "size_bytes")}
        out["url"] = url(v.get("blob_key"))
        if with_content:
            out["content"] = v.get("content")
        return out

    def aout(a: dict) -> dict:
        return {"id": a["id"], "logical_key": a["logical_key"], "type": a["type"], "stale": bool(a["stale"]),
                "stale_reason": a["stale_reason"], "current": vout(s.store.current(a["id"]))}

    def pout(p: dict) -> dict:
        for v in p["versions"]:
            v["url"] = url(v.pop("blob_key", None))
            full = s.store.version(v["id"])
            v["content"] = full["content"]
            v["inputs"] = [{"logical_key": i["logical_key"], "version": i["version"]} for i in s.store.inputs_of(v["id"])]
        return p

    def err(e: Exception, code=409):
        raise HTTPException(code, str(e))

    # ---- health / status
    @api.get("/health", response_model=Health)
    def health():
        return {"ok": True, "version": __version__}

    @api.get("/status", dependencies=A)
    def status():
        return s.status()

    @api.get("/budget", dependencies=A)
    def budget():
        return s.budget.summary()

    @api.get("/events", dependencies=A)
    def events(after: int = 0, limit: int = Query(200, le=1000)):
        return s.events(after, limit)

    # ---- projects / artifacts
    @api.get("/projects", dependencies=A)
    def projects():
        return s.db.all("SELECT id, kind, slug, title, series_id, current_revision, created_at FROM projects ORDER BY kind, slug")

    @api.get("/projects/{slug}/progress", dependencies=A)
    def project_progress(slug: str):
        """Production steps done so far and the next one (drives the 'Next step' pointer in the UI)."""
        return s.progress(slug)

    @api.get("/projects/{slug}/artifacts", response_model=list[ArtifactOut], dependencies=A)
    def project_artifacts(slug: str, type: str | None = None):
        p = s.store.project(slug) or err(KeyError(f"no project {slug}"), 404)
        q, args = "SELECT * FROM artifacts WHERE project_id=?", [p["id"]]
        if type:
            q += " AND type=?"
            args.append(type)
        return [aout(a) for a in s.db.all(q + " ORDER BY logical_key", *args)]

    @api.get("/artifacts/{key}", response_model=ArtifactOut, dependencies=A)
    def artifact(key: str):
        a = s.store.artifact(key) or err(KeyError(f"no artifact {key}"), 404)
        out = aout(a)
        out["versions"] = [{**v, "url": url(v.pop("blob_key"))} for v in s.store.versions(a["id"])]
        return out

    @api.get("/versions/{version_id}", response_model=VersionOut, dependencies=A)
    def version(version_id: str):
        v = s.store.version(version_id) or err(KeyError("no version"), 404)
        out = vout(v)
        out["inputs"] = [{"logical_key": i["logical_key"], "version": i["version"], "role": i["role"]}
                         for i in s.store.inputs_of(version_id)]
        return out

    # ---- proposals
    @api.get("/proposals", response_model=list[ProposalOut], dependencies=A)
    def proposals(status: str | None = "open", project: str | None = None):
        pid = (s.store.project(project) or {}).get("id") if project else None
        return [pout(p) for p in s.proposals.list(status, pid)]

    @api.get("/proposals/{pid}", response_model=ProposalOut, dependencies=A)
    def proposal(pid: str):
        return pout(s.proposals.get(pid) or err(KeyError("no proposal"), 404))

    @api.post("/proposals/{pid}/approve", response_model=ProposalOut, dependencies=A)
    def approve(pid: str, body: ApproveIn):
        try:
            return pout(s.approve(pid, body.hashes, body.reviewer, body.comment))
        except CommitError as e:
            err(e)

    @api.post("/proposals/{pid}/reject", response_model=ProposalOut, dependencies=A)
    def reject(pid: str, body: RejectIn):
        try:
            return pout(s.reject(pid, body.reviewer, body.comment))
        except CommitError as e:
            err(e)

    # ---- agents / models
    @api.get("/agents", dependencies=A)
    def agents():
        return [s.agent_info(a) for a in s.agents]

    @api.put("/agents/{agent_id}/model", dependencies=A)
    def set_model(agent_id: str, body: ModelChoiceIn):
        try:
            s.set_agent_model(agent_id, body.model_id)
        except ModelError as e:
            err(e, 422)
        return s.agent_info(agent_id)

    @api.get("/models", dependencies=A)
    def models():
        return s.models.list()

    @api.post("/models/discover", dependencies=A)
    def discover():
        try:
            return s.discover_models()
        except Exception as e:  # noqa: BLE001
            err(e, 502)

    # ---- jobs
    @api.post("/estimate", dependencies=A)
    def estimate(body: EstimateIn):
        a = s.agents.get(body.agent_id) or err(KeyError("unknown agent"), 404)
        why = s.preflight(a.id, body.payload)
        if why:  # the UI disables the button and shows this as the pointer to the next step
            raise HTTPException(409, why)
        try:
            p = a.Input.model_validate(body.payload)
            m = s.agent_model(a.id)
            return {"agent_id": a.id, "model_id": m["model_id"], "provider": m["provider"],
                    "estimated_cost_usd": round(float(a.estimate(p, s, m)), 4)}
        except Exception as e:  # noqa: BLE001
            err(e, 422)

    @api.post("/jobs", response_model=JobOut, dependencies=A)
    def submit(body: SubmitIn):
        try:
            return s.submit(body.agent_id, body.payload, depends_on=body.depends_on, confirm_cost=body.confirm_cost,
                            rerun=body.rerun)
        except (QueueError, ModelError, ValueError) as e:
            err(e, 422)

    @api.get("/jobs", response_model=list[JobOut], dependencies=A)
    def jobs(status: str | None = None, project: str | None = None, limit: int = Query(200, le=1000)):
        pid = (s.store.project(project) or {}).get("id") if project else None
        return s.queue.list(status, pid, limit)

    @api.get("/jobs/{job_id}", response_model=JobOut, dependencies=A)
    def job(job_id: str):
        return s.queue.get(job_id) or err(KeyError("no job"), 404)

    @api.post("/jobs/{job_id}/confirm", response_model=JobOut, dependencies=A)
    def confirm(job_id: str):
        try:
            return s.confirm(job_id)
        except QueueError as e:
            err(e)

    @api.post("/jobs/{job_id}/cancel", response_model=JobOut, dependencies=A)
    def cancel(job_id: str):
        try:
            return s.queue.cancel(job_id)
        except QueueError as e:
            err(e)

    # ---- maintenance
    @api.post("/import", dependencies=A)
    def do_import():
        return s.import_repo()

    @api.post("/sync", dependencies=A)
    def do_sync():
        return [pout(p) for p in s.sync()]

    # ---- media (signed, no session token: <img>/<video> tags cannot send headers)
    @api.get("/media/{key:path}", include_in_schema=False)
    def media(key: str, exp: int, sig: str, request: Request):
        if not verify_signature(media_secret, key, exp, sig):
            raise HTTPException(403, "invalid or expired media signature")
        known = s.db.one("SELECT mime FROM artifact_versions WHERE blob_key=?", key)
        if not known or not s.blobs.exists(key):
            raise HTTPException(404, "unknown media")
        p: Path = s.blobs.local_path(key)
        return FileResponse(p, media_type=known["mime"] or "application/octet-stream",
                            headers={"Cache-Control": "private, max-age=3600"})

    app.include_router(api)

    # ---- the built web UI (web/dist) is served from the same origin, so media URLs and the API just work
    dist = Path(os.environ.get("STORYFORGE_WEB_DIST", s.settings.root / "web" / "dist"))
    if (dist / "index.html").exists():
        from fastapi.staticfiles import StaticFiles
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):
            f = (dist / path).resolve()
            if path and dist.resolve() in f.parents and f.is_file():
                return FileResponse(f)
            return FileResponse(dist / "index.html")
    return app
