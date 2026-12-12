"""Persistent DAG job queue (blueprint 6, 13.1), backed by the database.

- Jobs carry an idempotency key: re-submitting the same work returns the existing job.
- A job runs only when every job it depends on has succeeded AND that job's proposal has been
  committed by the user (approval-gated DAG); failure, blocking or rejection cascades down.
- Workers claim jobs with a compare-and-set UPDATE and hold a lease they renew while running;
  an expired lease (crashed worker) puts the job back in the queue on recovery.
- Retryable errors back off exponentially with jitter; permanent ones fail at once.
- Paid jobs wait in `awaiting_confirmation` until the user confirms the shown cost, and every
  dispatch re-checks the budget caps.
The same interface can later be backed by Cloud Tasks (dispatch) + Cloud SQL (state).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import random
import uuid

from .db import DB, dumps, new_id, now

TERMINAL = ("succeeded", "failed", "blocked", "cancelled")


class QueueError(RuntimeError):
    pass


def _at(seconds: float) -> str:
    return (dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=seconds)).isoformat(timespec="milliseconds")


class JobQueue:
    def __init__(self, db: DB, lease_seconds: int = 120, base_backoff: float = 2.0):
        self.db = db
        self.lease_seconds = lease_seconds
        self.base_backoff = base_backoff

    # ---------------------------------------------------------------- submit
    @staticmethod
    def key_for(agent_id: str, payload: dict, depends_on=()) -> str:
        raw = json.dumps([agent_id, payload, sorted(depends_on)], sort_keys=True, default=str)
        return hashlib.sha256(raw.encode()).hexdigest()[:40]

    def submit(self, agent_id: str, payload: dict, *, project_id: str | None, capability: str | None,
               estimated_cost: float = 0.0, needs_confirmation: bool = False, depends_on=(), priority: int = 0,
               max_attempts: int = 3, idempotency_key: str | None = None, rerun: bool = False) -> dict:
        key = idempotency_key or self.key_for(agent_id, payload, depends_on)
        if rerun:
            key = f"{key}:{uuid.uuid4().hex[:8]}"
        with self.db.tx():
            old = self.db.one("SELECT * FROM jobs WHERE idempotency_key=?", key)
            if old:
                if old["status"] not in ("failed", "cancelled", "blocked"):
                    return self.get(old["id"])
                # a failed/cancelled attempt may be resubmitted: retire its key
                self.db.exec("UPDATE jobs SET idempotency_key=? WHERE id=?", f"{key}:retired:{old['id']}", old["id"])
            for d in depends_on:
                if not self.db.one("SELECT id FROM jobs WHERE id=?", d):
                    raise QueueError(f"unknown dependency {d}")
            jid = new_id("job")
            status = "awaiting_confirmation" if needs_confirmation else "queued"
            self.db.exec("INSERT INTO jobs(id, project_id, agent_id, payload_json, status, priority, max_attempts,"
                         " idempotency_key, capability, estimated_cost_usd, cost_confirmed, scheduled_at, created_at)"
                         " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", jid, project_id, agent_id, dumps(payload), status,
                         priority, max_attempts, key, capability, estimated_cost, 0 if needs_confirmation else 1,
                         now(), now())
            for d in depends_on:
                self.db.exec("INSERT INTO job_deps(job_id, depends_on) VALUES (?,?)", jid, d)
            dep_bad = self.db.one("SELECT j.status FROM job_deps d JOIN jobs j ON j.id=d.depends_on WHERE d.job_id=? "
                                  "AND j.status IN ('failed','blocked','cancelled')", jid)
            if dep_bad:
                self._set(jid, "blocked", {"reason": "a dependency already ended without success"})
            self.db.event("JOB_QUEUED", project_id, jid, agent=agent_id, status=status, estimate=estimated_cost)
        return self.get(jid)

    # ---------------------------------------------------------------- read
    def get(self, job_id: str) -> dict | None:
        j = self.db.one("SELECT * FROM jobs WHERE id=?", job_id)
        if not j:
            return None
        j["payload"] = json.loads(j.pop("payload_json"))
        j["error"] = json.loads(j.pop("error_json")) if j.get("error_json") else None
        j["depends_on"] = [r["depends_on"] for r in self.db.all("SELECT depends_on FROM job_deps WHERE job_id=?", job_id)]
        return j

    def list(self, status: str | None = None, project_id: str | None = None, limit: int = 200) -> list[dict]:
        q, a = "SELECT id FROM jobs WHERE 1=1", []
        if status:
            q += " AND status=?"
            a.append(status)
        if project_id:
            q += " AND project_id=?"
            a.append(project_id)
        return [self.get(r["id"]) for r in self.db.all(q + f" ORDER BY created_at DESC LIMIT {int(limit)}", *a)]

    def pending(self) -> int:
        """Jobs that are running or will become claimable without user action (deps done, maybe backing off)."""
        return int(self.db.scalar(
            "SELECT COUNT(*) FROM jobs j WHERE j.status='running' OR (j.status='queued' AND NOT EXISTS ("
            " SELECT 1 FROM job_deps d JOIN jobs p ON p.id=d.depends_on LEFT JOIN proposals pr ON pr.id=p.proposal_id"
            " WHERE d.job_id=j.id AND (p.status<>'succeeded' OR (pr.id IS NOT NULL AND pr.status<>'committed'))))"))

    def counts(self) -> dict:
        return {r["status"]: r["n"] for r in self.db.all("SELECT status, COUNT(*) AS n FROM jobs GROUP BY status")}

    # ---------------------------------------------------------------- user actions
    def confirm(self, job_id: str, budget_ok) -> dict:
        """budget_ok(job) -> (ok, reason). Moves awaiting_confirmation -> queued."""
        j = self.get(job_id)
        if not j or j["status"] != "awaiting_confirmation":
            raise QueueError(f"job is {j and j['status']}; only jobs awaiting confirmation can be confirmed")
        ok, reason = budget_ok(j)
        if not ok:
            raise QueueError(reason)
        with self.db.tx():
            self.db.exec("UPDATE jobs SET status='queued', cost_confirmed=1, error_json=NULL, scheduled_at=? "
                         "WHERE id=? AND status='awaiting_confirmation'", now(), job_id)
            self.db.event("JOB_CONFIRMED", j["project_id"], job_id, estimate=j["estimated_cost_usd"])
        return self.get(job_id)

    def cancel(self, job_id: str) -> dict:
        j = self.get(job_id)
        if not j or j["status"] in TERMINAL:
            raise QueueError(f"job is {j and j['status']}")
        with self.db.tx():
            # a running job keeps running at the provider; its late result is discarded (orphaned)
            self._set(job_id, "cancelled", {"reason": "cancelled by user", "was": j["status"]})
            self._cascade(job_id)
        return self.get(job_id)

    # ---------------------------------------------------------------- workers
    def claim(self, worker_id: str, capability_limits: dict | None = None, gate=None) -> dict | None:
        """Atomically take the best ready job. gate(job) -> (ok, reason) may park it (budget)."""
        limits = capability_limits or {}
        running = {r["capability"]: r["n"] for r in self.db.all(
            "SELECT capability, COUNT(*) AS n FROM jobs WHERE status='running' GROUP BY capability")}
        rows = self.db.all(
            "SELECT j.id, j.capability FROM jobs j WHERE j.status='queued' AND j.scheduled_at<=? AND NOT EXISTS ("
            " SELECT 1 FROM job_deps d JOIN jobs p ON p.id=d.depends_on LEFT JOIN proposals pr ON pr.id=p.proposal_id"
            " WHERE d.job_id=j.id AND (p.status<>'succeeded' OR (pr.id IS NOT NULL AND pr.status<>'committed')))"
            " ORDER BY j.priority DESC, j.created_at LIMIT 50", now())
        for r in rows:
            fam = (r["capability"] or "").split(".")[0]
            lim = limits.get(fam)
            if lim is not None and sum(n for c, n in running.items() if c and c.split(".")[0] == fam) >= lim:
                continue
            if gate:
                ok, reason = gate(self.get(r["id"]))
                if not ok:
                    with self.db.tx():
                        self.db.exec("UPDATE jobs SET status='awaiting_confirmation', cost_confirmed=0, error_json=? "
                                     "WHERE id=? AND status='queued'", dumps({"reason": reason, "kind": "budget"}), r["id"])
                    continue
            with self.db.tx():
                res = self.db.exec("UPDATE jobs SET status='running', lease_owner=?, lease_expires_at=?, attempt=attempt+1,"
                                   " started_at=? WHERE id=? AND status='queued'", worker_id, _at(self.lease_seconds),
                                   now(), r["id"])
                if res.rowcount == 1:
                    j = self.get(r["id"])
                    self.db.event("JOB_STARTED", j["project_id"], j["id"], worker=worker_id, attempt=j["attempt"])
                    return j
        return None

    def heartbeat(self, job_id: str, worker_id: str) -> bool:
        res = self.db.exec("UPDATE jobs SET lease_expires_at=? WHERE id=? AND lease_owner=? AND status='running'",
                           _at(self.lease_seconds), job_id, worker_id)
        return res.rowcount == 1

    def still_mine(self, job_id: str, worker_id: str) -> bool:
        return bool(self.db.one("SELECT 1 AS x FROM jobs WHERE id=? AND lease_owner=? AND status='running'",
                                job_id, worker_id))

    def succeed(self, job_id: str, proposal_id: str | None):
        with self.db.tx():
            self.db.exec("UPDATE jobs SET status='succeeded', proposal_id=?, completed_at=?, lease_owner=NULL,"
                         " lease_expires_at=NULL WHERE id=? AND status='running'", proposal_id, now(), job_id)
            j = self.get(job_id)
            self.db.event("JOB_COMPLETED", j["project_id"], job_id, proposal=proposal_id)

    def fail(self, job_id: str, error: dict, retryable: bool):
        with self.db.tx():
            j = self.get(job_id)
            if j["status"] != "running":
                return
            if retryable and j["attempt"] < j["max_attempts"]:
                delay = self.base_backoff * (2 ** (j["attempt"] - 1)) * (0.75 + random.random() / 2)
                self.db.exec("UPDATE jobs SET status='queued', lease_owner=NULL, lease_expires_at=NULL, scheduled_at=?,"
                             " error_json=? WHERE id=?", _at(delay), dumps({**error, "retry_in_s": round(delay, 2)}),
                             job_id)
                self.db.event("JOB_RETRY", j["project_id"], job_id, attempt=j["attempt"], error=error)
                return
            self._set(job_id, "failed", error)
            self.db.event("JOB_FAILED", j["project_id"], job_id, error=error)
            self._cascade(job_id)

    def block(self, job_id: str, reason: dict):
        with self.db.tx():
            self._set(job_id, "blocked", reason)
            self._cascade(job_id)

    def recover(self) -> dict:
        """On startup: re-queue jobs whose worker died (lease expired)."""
        out = {"requeued": [], "completed": [], "failed": []}
        for j in self.db.all("SELECT id, attempt, max_attempts, project_id FROM jobs WHERE status='running' "
                             "AND lease_expires_at<?", now()):
            with self.db.tx():
                prop = self.db.one("SELECT id FROM proposals WHERE job_id=?", j["id"])
                if prop:  # output was persisted before the crash: finish the job
                    self.db.exec("UPDATE jobs SET status='succeeded', proposal_id=?, completed_at=?, lease_owner=NULL "
                                 "WHERE id=?", prop["id"], now(), j["id"])
                    out["completed"].append(j["id"])
                elif j["attempt"] >= j["max_attempts"]:
                    self._set(j["id"], "failed", {"reason": "worker lease expired on the last attempt"})
                    self._cascade(j["id"])
                    out["failed"].append(j["id"])
                else:
                    self.db.exec("UPDATE jobs SET status='queued', lease_owner=NULL, lease_expires_at=NULL, scheduled_at=? "
                                 "WHERE id=?", now(), j["id"])
                    out["requeued"].append(j["id"])
                self.db.event("JOB_RECOVERED", j["project_id"], j["id"], outcome=[k for k, v in out.items() if j["id"] in v][0])
        return out

    def proposal_rejected(self, proposal_id: str):
        """Dependents of the job that produced a rejected proposal can never run: block them."""
        j = self.db.one("SELECT id FROM jobs WHERE proposal_id=?", proposal_id)
        if j:
            with self.db.tx():
                self._cascade(j["id"])

    # ---------------------------------------------------------------- internals
    def _set(self, job_id, status, error):
        self.db.exec("UPDATE jobs SET status=?, error_json=?, completed_at=?, lease_owner=NULL, lease_expires_at=NULL "
                     "WHERE id=?", status, dumps(error), now(), job_id)

    def _cascade(self, job_id):
        for d in self.db.all("SELECT job_id FROM job_deps WHERE depends_on=?", job_id):
            j = self.db.one("SELECT status, project_id FROM jobs WHERE id=?", d["job_id"])
            if j["status"] in ("queued", "awaiting_confirmation"):
                self._set(d["job_id"], "blocked", {"reason": f"dependency {job_id} did not succeed"})
                self.db.event("JOB_BLOCKED", j["project_id"], d["job_id"], dependency=job_id)
                self._cascade(d["job_id"])
