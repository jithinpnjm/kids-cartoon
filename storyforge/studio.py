"""Studio: wires settings, database, storage, secrets, registry, agents, queue and the orchestrator.

    s = Studio()                                   # repo root, SQLite, local storage
    job = s.submit("story_architect", {"episode": "ep01"})
    Worker(s).run_until_idle()                     # or: python -m storyforge worker
    s.proposals.approve(prop_id, [hashes], reviewer="Jithin")
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import traceback

from . import keys as K
from .agents.base import Blocked, Ctx
from .agents.catalog import AGENTS
from .budget import BudgetGuard
from .config import Settings
from .contracts import AgentResult, ModelSelectionRequest
from .db import DB, dumps, new_id, now
from .importer import Importer
from .prompts import load as load_prompt
from .proposals import Proposals
from .providers.base import Provider, ProviderError
from .providers.mock import MockProvider
from .queue import JobQueue, QueueError
from .registry import ModelError, ModelRegistry
from .secrets import GEMINI, make_secrets, redact
from .storage import make_blob_store
from .store import ArtifactStore


class Studio:
    def __init__(self, settings: Settings | None = None, **overrides):
        self.settings = settings or Settings(**overrides)
        st = self.settings
        self.db = DB(st.database_url)
        self.blobs = make_blob_store(st.storage, st.root)
        self.store = ArtifactStore(self.db, self.blobs)
        self.proposals = Proposals(self.db, self.store)
        self.secrets = make_secrets(st.secrets, st.root)
        self.models = ModelRegistry(self.db)
        self.queue = JobQueue(self.db, st.lease_seconds)
        self.budget = BudgetGuard(self.db, st.root / "ledger.csv", st.budget_job_usd, st.budget_episode_usd,
                                  st.budget_month_usd)
        self.agents = AGENTS
        self._providers: dict[str, Provider] = {}
        self._seed_agents()

    # ---------------------------------------------------------------- setup
    def _seed_agents(self):
        for aid in self.agents:
            if not self.db.one("SELECT agent_id FROM agent_settings WHERE agent_id=?", aid):
                self.db.exec("INSERT INTO agent_settings(agent_id, enabled, model_id, updated_at) VALUES (?,?,?,?)",
                             aid, 1, None, now())

    def import_repo(self) -> dict:
        return Importer(self.store, self.settings.series_slug, self.settings.series_title).run()

    def sync(self) -> list[dict]:
        return Importer(self.store, self.settings.series_slug, self.settings.series_title).sync(self.proposals)

    def set_provider(self, name: str, provider: Provider):
        """Inject a provider instance (tests: a MockProvider with a failure plan)."""
        self._providers[name] = provider

    def provider(self, name: str) -> Provider:
        if name not in self._providers:
            if name == "mock":
                self._providers[name] = MockProvider()
            elif name == "local":
                from .providers.base import LocalProvider
                self._providers[name] = LocalProvider()
            elif name == "google":
                key = self.secrets.get(GEMINI)
                if not key:
                    raise ProviderError("GEMINI_API_KEY not found in Keychain, environment or .env", kind="auth")
                from .providers.gemini import GeminiProvider
                self._providers[name] = GeminiProvider(key, self.models.price,
                                                       state_dir=self.settings.root / ".storyforge")
            else:
                raise ProviderError(f"unknown provider {name}", kind="permanent")
        return self._providers[name]

    # ---------------------------------------------------------------- agents & models
    def agent_model(self, agent_id: str) -> dict:
        agent = self.agents[agent_id]
        row = self.db.one("SELECT model_id FROM agent_settings WHERE agent_id=?", agent_id)
        if row and row["model_id"]:
            why = self.models.why_not(row["model_id"], agent.capability)
            if why:
                raise ModelError(why)
            return self.models.get(row["model_id"])
        pref = self.models.preferred_for(agent_id)
        cands = self.models.candidates(ModelSelectionRequest(required_capability=agent.capability,
                                                             preferred_provider=self.settings.default_provider,
                                                             preferred_model=pref))
        cands = [c for c in cands if c["provider"] in (self.settings.default_provider, "local")]
        if not cands:  # never fall back silently to a different provider (e.g. offline mock output)
            raise ModelError(f"no {self.settings.default_provider} model offers {agent.capability}")
        return cands[0]

    def checker(self, tier: str, like_model: dict | None = None):
        """(model, provider) for an inline check. Offline (mock) agents are checked by the mock LLM."""
        if like_model and like_model.get("provider") == "mock":
            m = self.models.get("mock-llm")
        else:
            m = self.models.for_check(tier)
        return (m, self.provider(m["provider"])) if m else None

    # ---------------------------------------------------------------- step order (UI gating)
    STEPS = [("brief", "Brief", "creative_director"), ("script", "Script", "story_architect"),
             ("storyboard", "Storyboard", "storyboard_director"), ("keyframes", "Keyframes", "visual_artist"),
             ("clips", "Animation", "animation_director"), ("voices", "Voices", "voice_director"),
             ("timeline", "Edit (timeline)", "executive_editor"), ("final", "Render", "renderer"),
             ("final_qa", "Final QA", "final_qa")]

    def progress(self, ep: str) -> dict:
        """Which production steps are done for an episode, and the next one to do."""
        def done(key):
            a = self.store.artifact(key)
            return bool(a and not a["stale"] and self.store.current(key))
        from .agents.catalog import committed_script
        s = committed_script(self, ep)
        shots = [sh for sc in s.get("scenes", []) for sh in sc.get("shots", [])]
        lines = [K.line(ep, sh["id"], i, d["who"])[0] for sh in shots for i, d in enumerate(sh.get("dialogue", []))
                 if d.get("who") != "narrator"]
        state = {
            "brief": done(K.brief(ep)[0]), "script": done(K.script(ep)[0]), "storyboard": done(K.storyboard(ep)[0]),
            "keyframes": bool(shots) and all(done(K.keyframe(ep, sh["id"])[0]) for sh in shots),
            "clips": bool(shots) and all(done(K.clip(ep, sh["id"])[0]) for sh in shots),
            "voices": all(done(k) for k in lines) if shots else False,
            "timeline": done(K.timeline(ep)[0]), "final": done(K.final(ep)[0]),
            "final_qa": done(K.final_qa(ep)[0]),
        }
        # an imported episode (episode.yaml written by hand) has a script but no brief: the brief is behind it
        state["brief"] = state["brief"] or state["script"]
        steps = [{"id": i, "label": lbl, "agent": a, "done": state[i]} for i, lbl, a in self.STEPS]
        nxt = next((x for x in steps if not x["done"]), None)
        return {"episode": ep, "steps": steps, "next": nxt}

    # what each stage button needs approved first (voices, music and checks may run any time after the script)
    GATES = {"storyboard_director": ["script"], "visual_artist": ["script", "storyboard"],
             "animation_director": ["script"], "executive_editor": ["script", "keyframes"],
             "renderer": ["timeline"], "final_qa": ["final"]}

    def preflight(self, agent_id: str, payload: dict) -> str | None:
        """Why a stage can't run yet, as 'Next step: X'; None when it can."""
        ep = payload.get("episode")
        if not ep or agent_id not in self.GATES:
            return None
        st = {x["id"]: x for x in self.progress(ep)["steps"]}
        for step in self.GATES[agent_id]:
            if not st[step]["done"]:
                return f"Next step: {st[step]['label']} - approve it before this step"
        if agent_id == "animation_director" and payload.get("shot") \
                and not self._done_key(K.keyframe(ep, payload["shot"])[0]):
            return f"Next step: approve the keyframe for {payload['shot']} (Storyboard page)"
        return None

    def _done_key(self, key: str) -> bool:
        a = self.store.artifact(key)
        return bool(a and not a["stale"] and self.store.current(key))

    def set_agent_model(self, agent_id: str, model_id: str | None):
        if agent_id not in self.agents:
            raise ModelError(f"unknown agent {agent_id}")
        if model_id:
            why = self.models.why_not(model_id, self.agents[agent_id].capability)
            if why:
                raise ModelError(why)
        self.db.exec("UPDATE agent_settings SET model_id=?, updated_at=? WHERE agent_id=?", model_id, now(), agent_id)

    def use_mock_models(self):
        for aid, a in self.agents.items():
            m = next((c for c in self.models.candidates(ModelSelectionRequest(required_capability=a.capability,
                                                                              preferred_provider="mock"))
                      if c["provider"] == "mock"), None)
            if m:  # local tools (FFmpeg) have no mock: they stay real
                self.set_agent_model(aid, m["model_id"])

    def agent_info(self, agent_id: str) -> dict:
        a = self.agents[agent_id]
        p = load_prompt(agent_id)
        try:
            m = self.agent_model(agent_id)["model_id"]
            m_err = None
        except ModelError as e:
            m, m_err = None, str(e)
        compatible = [c["model_id"] for c in self.models.candidates(
            ModelSelectionRequest(required_capability=a.capability, preferred_provider=None))]
        return {**a.describe(), "prompt_version": p.version, "prompt_sha256": p.sha256, "model_id": m,
                "model_error": m_err, "compatible_models": compatible}

    def discover_models(self) -> dict:
        return self.models.discover("google", self.provider("google").list_models())

    # ---------------------------------------------------------------- projects
    def project_for(self, payload: dict) -> str:
        series = self.store.ensure_project("series", self.settings.series_slug, self.settings.series_title)
        ep = payload.get("episode")
        if not ep:
            return series
        return self.store.ensure_project("episode", ep, payload.get("title") or ep, series_id=series)

    # ---------------------------------------------------------------- submit
    def submit(self, agent_id: str, payload: dict, *, depends_on=(), confirm_cost: bool = False, rerun: bool = False,
               priority: int | None = None, max_attempts: int = 3) -> dict:
        from .agents.base import PRIORITY
        agent = self.agents.get(agent_id)
        if not agent:
            raise QueueError(f"unknown agent {agent_id}")
        p = agent.Input.model_validate(payload)
        model = self.agent_model(agent_id)
        try:
            est = float(agent.estimate(p, self, model))
        except Exception:  # noqa: BLE001  (inputs not committed yet: estimate at dispatch)
            est = 0.0
        project_id = self.project_for(payload)
        paid = est > 0 or model["provider"] not in ("mock", "local")
        needs_conf = self.settings.confirm_paid_jobs and paid and not confirm_cost
        if confirm_cost and paid:
            b = self.budget.check(est, payload.get("episode"), project_id)
            if not b.ok:
                raise QueueError(b.reason)
        return self.queue.submit(agent_id, p.model_dump(), project_id=project_id, capability=agent.capability,
                                 estimated_cost=est, needs_confirmation=needs_conf, depends_on=depends_on,
                                 priority=PRIORITY[agent.priority] if priority is None else priority,
                                 max_attempts=max_attempts, rerun=rerun)

    def confirm(self, job_id: str) -> dict:
        """The user accepted the shown estimate: queue the job if the budget caps allow it."""
        def check(job):
            b = self.budget.check(job["estimated_cost_usd"], job["payload"].get("episode"), job["project_id"])
            return b.ok, b.reason
        return self.queue.confirm(job_id, check)

    def _budget_gate(self, job: dict):
        model = self.agent_model(job["agent_id"])
        if model["provider"] == "mock":
            return True, ""
        if self.settings.confirm_paid_jobs and not job["cost_confirmed"]:
            return False, "paid job needs cost confirmation"
        ep = job["payload"].get("episode")
        reserved = job["estimated_cost_usd"] if job["status"] in ("queued", "running") else 0.0
        b = self.budget.check(job["estimated_cost_usd"], ep, job["project_id"], already_reserved=reserved)
        return b.ok, b.reason

    # ---------------------------------------------------------------- execute (one job)
    def execute(self, job: dict, worker_id: str = "inline") -> dict:
        """Run one claimed job end to end: resolve inputs, call the agent, persist the proposal."""
        agent = self.agents[job["agent_id"]]
        exec_id = new_id("exe")
        ctx_ref: list = []  # so failures can still record what was already paid for
        started = now()
        try:
            p = agent.Input.model_validate(job["payload"])
            model = self.agent_model(agent.id)
            prompt = load_prompt(agent.id)
            inputs, missing, stale_opt = {}, [], []
            for need in agent.requires(p, self):
                a = self.store.artifact(need.key)
                cur = self.store.current(need.key) if a else None
                if cur is None or a["stale"]:
                    if need.required:
                        missing.append(need.key + (" (stale)" if cur else ""))
                    elif cur is not None:
                        stale_opt.append(need.key)
                    continue
                inputs[need.key] = {**cur, "artifact_id": a["id"]}
            if missing:
                raise Blocked("required inputs are missing or stale", missing)
            fp = hashlib.sha256(dumps([agent.id, prompt.sha256, model["model_id"], p.model_dump(),
                                       sorted((k, v["content_hash"]) for k, v in inputs.items())]).encode()).hexdigest()
            self.db.exec("INSERT INTO agent_executions(id, job_id, agent_id, model_profile_json, prompt_version, prompt_hash,"
                         " input_fingerprint, status, started_at) VALUES (?,?,?,?,?,?,?,?,?)", exec_id, job["id"],
                         agent.id, dumps(model), prompt.version, prompt.sha256, fp, "running", started)
            ctx = Ctx(self, agent, p, model, self.provider(model["provider"]), prompt, inputs, exec_id)
            ctx_ref.append(ctx)
            if stale_opt:
                ctx.warnings.append(f"skipped stale optional inputs: {stale_opt}")
            result = agent.run(ctx)
            # cancelled or lease lost while the provider was working: discard (orphaned result)
            if worker_id != "inline" and not self.queue.still_mine(job["id"], worker_id):
                self._finish_exec(exec_id, "orphaned", ctx)
                self.db.event("JOB_ORPHANED", job["project_id"], job["id"], cost=ctx.cost)
                self._record_cost(ctx, job)
                return {"status": "orphaned"}
            prop = self._persist(job, agent, ctx, result, model, prompt, exec_id)
            self._record_cost(ctx, job)
            self._finish_exec(exec_id, "succeeded", ctx)
            self.queue.succeed(job["id"], prop["id"])
            return {"status": "succeeded", "proposal": prop}
        except Blocked as b:
            res = AgentResult(status="BLOCKED", summary=str(b), reason=str(b), missing=b.missing)
            self._exec_error(exec_id, job, agent, started, {"kind": "blocked", "reason": str(b), "missing": b.missing})
            self.queue.block(job["id"], {"kind": "blocked", "reason": str(b), "missing": b.missing})
            return {"status": "blocked", "result": res.model_dump()}
        except ProviderError as e:
            if ctx_ref:
                if e.usage is not None:
                    ctx_ref[0].usage.append(e.usage)
                self._record_cost(ctx_ref[0], job, failed=True)
            key = self.secrets.get(GEMINI) if model_is_google(self, agent.id) else None
            err = {"kind": e.kind, "message": redact(str(e), key or "")}
            if e.provider_request_id:  # e.g. the paid video file the retry downloads again
                err["provider_file"] = e.provider_request_id
            self._exec_error(exec_id, job, agent, started, err)
            self.queue.fail(job["id"], err, e.retryable)
            return {"status": "failed", "error": err}
        except Exception as e:  # noqa: BLE001
            if ctx_ref:
                self._record_cost(ctx_ref[0], job, failed=True)
            err = {"kind": "permanent", "message": redact(f"{type(e).__name__}: {e}"),
                   "trace": redact(traceback.format_exc(limit=4))[-1500:]}
            self._exec_error(exec_id, job, agent, started, err)
            self.queue.fail(job["id"], err, False)
            return {"status": "failed", "error": err}

    def _persist(self, job, agent, ctx: Ctx, result: AgentResult, model, prompt, exec_id) -> dict:
        """Write every output as an immutable proposed version, then the proposal (atomically)."""
        with self.db.tx():
            vids = []
            per_out_cost = round(ctx.cost / max(1, len(ctx.outputs)), 6)
            for o in ctx.outputs:
                pid = job["project_id"]
                if o.logical_key.startswith(("character.", "location.", "bible.")):
                    pid = self.store.ensure_project("series", self.settings.series_slug, self.settings.series_title)
                a = self.store.ensure_artifact(pid, o.artifact_type, o.logical_key, o.working_key)
                v = self.store.add_version(
                    a["id"], content=o.content, data=o.media.data if o.media else None,
                    suffix=o.media.suffix if o.media else "", inputs=[ctx.inputs[k]["id"] for k in o.based_on],
                    agent_id=agent.id, execution_id=exec_id, provider=model["provider"], model_id=model["model_id"],
                    prompt_version=prompt.version, prompt_hash=prompt.sha256, params=job["payload"],
                    usage={"calls": [u.__dict__ for u in ctx.usage]}, cost_usd=per_out_cost)
                vids.append(v["id"])
            return self.proposals.create(job["project_id"], result, vids, agent_id=agent.id, execution_id=exec_id,
                                         job_id=job["id"])

    def _record_cost(self, ctx: Ctx, job, failed: bool = False):
        for u in ctx.usage:
            self.db.exec("INSERT INTO cost_ledger(id, execution_id, project_id, provider, model_id, kind, units,"
                         " estimated_usd, actual_usd, asset, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                         new_id("cost"), ctx.execution_id, job["project_id"], ctx.model["provider"], u.model_id,
                         u.kind, u.units, job["estimated_cost_usd"], u.cost_usd,
                         ctx.outputs[0].working_key if ctx.outputs else None, now())
            if u.cost_usd > 0:  # keep ledger.csv (the Studio's spend record) complete
                f = self.settings.root / "ledger.csv"
                new = not f.exists()
                with f.open("a", newline="") as fh:
                    w = csv.writer(fh)
                    if new:
                        w.writerow(["time", "kind", "model", "units", "usd", "asset"])
                    w.writerow([dt.datetime.now().isoformat(timespec="seconds"), u.kind, u.model_id, u.units,
                                f"{u.cost_usd:.4f}", (ctx.outputs[0].working_key if ctx.outputs else job["agent_id"])
                                + (" (FAILED - paid, no output)" if failed else "")])

    def _finish_exec(self, exec_id, status, ctx: Ctx):
        self.db.exec("UPDATE agent_executions SET status=?, usage_json=?, cost_usd=?, finished_at=? WHERE id=?",
                     status, dumps([u.__dict__ for u in ctx.usage]), ctx.cost, now(), exec_id)

    def _exec_error(self, exec_id, job, agent, started, err):
        if self.db.one("SELECT id FROM agent_executions WHERE id=?", exec_id):
            self.db.exec("UPDATE agent_executions SET status=?, error_json=?, finished_at=? WHERE id=?",
                         err["kind"], dumps(err), now(), exec_id)
        else:
            self.db.exec("INSERT INTO agent_executions(id, job_id, agent_id, status, error_json, started_at, finished_at)"
                         " VALUES (?,?,?,?,?,?,?)", exec_id, job["id"], agent.id, err["kind"], dumps(err), started, now())

    # ---------------------------------------------------------------- approvals
    def approve(self, proposal_id: str, hashes, reviewer: str, comment: str = "") -> dict:
        return self.proposals.approve(proposal_id, hashes, reviewer, comment)

    def reject(self, proposal_id: str, reviewer: str, comment: str = "") -> dict:
        p = self.proposals.reject(proposal_id, reviewer, comment)
        self.queue.proposal_rejected(proposal_id)
        return p

    # ---------------------------------------------------------------- overview
    def status(self) -> dict:
        return {"projects": self.db.all("SELECT id, kind, slug, title, current_revision FROM projects ORDER BY kind, slug"),
                "artifacts": self.db.scalar("SELECT COUNT(*) FROM artifacts"),
                "stale": self.db.scalar("SELECT COUNT(*) FROM artifacts WHERE stale=1"),
                "open_proposals": self.db.scalar("SELECT COUNT(*) FROM proposals WHERE status='open'"),
                "jobs": self.queue.counts(), "budget": self.budget.summary(),
                "api_key_source": self.secrets.source(GEMINI)}

    def events(self, after: int = 0, limit: int = 200) -> list[dict]:
        rows = self.db.all("SELECT * FROM events WHERE seq>? ORDER BY seq LIMIT ?", after, limit)
        for r in rows:
            r["data"] = json.loads(r.pop("data_json"))
        return rows


def model_is_google(studio: Studio, agent_id: str) -> bool:
    try:
        return studio.agent_model(agent_id)["provider"] == "google"
    except Exception:  # noqa: BLE001
        return False
