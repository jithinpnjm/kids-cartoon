"""Proposal -> approval -> commit, and dependency invalidation (blueprint 9).

Agents only *propose*. A proposal groups the proposed versions of one agent result.
Committing requires an approval naming the exact content hash of every version in it, runs in
one transaction, supersedes the previous current versions, publishes the working files, and marks
stale only the artifacts that were built (directly or transitively) from a replaced version.
"""
from __future__ import annotations

import json

from .contracts import AgentResult, validate_content
from .db import DB, dumps, new_id, now
from .store import ArtifactStore


class CommitError(RuntimeError):
    pass


class Proposals:
    def __init__(self, db: DB, store: ArtifactStore):
        self.db = db
        self.store = store

    # ---------------------------------------------------------------- create / read
    def create(self, project_id: str, result: AgentResult, version_ids: list[str], agent_id=None,
               execution_id=None, job_id=None) -> dict:
        invalid = []
        for vid in version_ids:
            v = self.store.version(vid)
            a = self.store.artifact(v["artifact_id"])
            if v["content"] is not None:
                err = validate_content(a["type"], v["content"])
                if err:
                    invalid.append({"artifact": a["logical_key"], "error": err})
        status = "invalid" if invalid or not result.validation.passed else "open"
        impact = self.impact(version_ids)
        if invalid:
            impact["invalid"] = invalid
        pid = new_id("prop")
        with self.db.tx():
            self.db.exec("INSERT INTO proposals(id, project_id, job_id, execution_id, agent_id, summary, status,"
                         " result_json, impact_json, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                         pid, project_id, job_id, execution_id, agent_id, result.summary, status,
                         result.model_dump_json(), dumps(impact), now())
            for vid in version_ids:
                self.db.exec("INSERT INTO proposal_versions(proposal_id, version_id) VALUES (?,?)", pid, vid)
            self.db.event("ARTIFACT_VALIDATED", project_id, pid, status=status, invalid=invalid)
        return self.get(pid)

    def get(self, proposal_id: str) -> dict | None:
        p = self.db.one("SELECT * FROM proposals WHERE id=?", proposal_id)
        if not p:
            return None
        p["impact"] = json.loads(p.pop("impact_json"))
        p["result"] = json.loads(p.pop("result_json"))
        p["versions"] = self.db.all(
            "SELECT v.id, v.version, v.content_hash, v.status, v.blob_key, v.mime, a.logical_key, a.type, a.id AS artifact_id "
            "FROM proposal_versions pv JOIN artifact_versions v ON v.id=pv.version_id "
            "JOIN artifacts a ON a.id=v.artifact_id WHERE pv.proposal_id=? ORDER BY a.logical_key", proposal_id)
        return p

    def list(self, status: str | None = None, project_id: str | None = None) -> list[dict]:
        q, args = "SELECT id FROM proposals WHERE 1=1", []
        if status:
            q += " AND status=?"
            args.append(status)
        if project_id:
            q += " AND project_id=?"
            args.append(project_id)
        return [self.get(r["id"]) for r in self.db.all(q + " ORDER BY created_at", *args)]

    # ---------------------------------------------------------------- impact / staleness
    def _descendants(self, version_ids, current_only: bool) -> list[str]:
        """Artifacts built (transitively) from these versions; optionally only via current versions."""
        seen, out, frontier = set(), [], list(version_ids)
        while frontier:
            vid = frontier.pop()
            for ch in self.store.children_of(vid):
                if ch["id"] in seen:
                    continue
                seen.add(ch["id"])
                if current_only and self.store.artifact(ch["artifact_id"])["current_version_id"] != ch["id"]:
                    continue
                if ch["artifact_id"] not in out:
                    out.append(ch["artifact_id"])
                frontier.append(ch["id"])
        return out

    def impact(self, version_ids: list[str]) -> dict:
        """What becomes stale if these proposed versions are committed (blueprint 9.2)."""
        replaced = []
        for vid in version_ids:
            a = self.store.artifact(self.store.version(vid)["artifact_id"])
            if a["current_version_id"] and a["current_version_id"] != vid:
                replaced.append(a["current_version_id"])
        stale = self._descendants(replaced, current_only=True)
        return {"stale_nodes": [self.store.artifact(a)["logical_key"] for a in stale], "replaces": len(replaced)}

    def refresh_stale(self, artifact_ids: list[str] | None = None):
        """Stale = the current version used a non-current input, or an input that is itself stale."""
        ids = artifact_ids if artifact_ids is not None else [
            r["id"] for r in self.db.all("SELECT id FROM artifacts WHERE current_version_id IS NOT NULL")]
        changed = True
        while changed:  # fixed point so staleness flows down chains
            changed = False
            for aid in ids:
                a = self.store.artifact(aid)
                if not a["current_version_id"]:
                    continue
                reason = None
                for inp in self.store.inputs_of(a["current_version_id"]):
                    if inp["artifact_id"] == aid:  # a revision built from its own previous version
                        continue
                    pa = self.store.artifact(inp["artifact_id"])
                    if pa["current_version_id"] != inp["id"]:
                        reason = f"{pa['logical_key']} changed (was built from v{inp['version']})"
                        break
                    if pa["stale"]:
                        reason = f"{pa['logical_key']} is stale"
                        break
                if bool(reason) != bool(a["stale"]):
                    self.db.exec("UPDATE artifacts SET stale=?, stale_reason=? WHERE id=?",
                                 1 if reason else 0, reason, aid)
                    if reason:
                        self.db.event("DEPENDENCY_STALE", a["project_id"], aid, reason=reason)
                    changed = True

    # ---------------------------------------------------------------- decisions
    def approve(self, proposal_id: str, hashes, reviewer: str, comment: str = "") -> dict:
        """Commit. `hashes` (list or {version_id: hash}) must equal the proposed versions' content hashes."""
        p = self.get(proposal_id)
        if not p:
            raise CommitError("no such proposal")
        if p["status"] != "open":
            raise CommitError(f"proposal is {p['status']}; only open proposals can be committed")
        want = set(hashes.values() if isinstance(hashes, dict) else hashes)
        if want != {v["content_hash"] for v in p["versions"]}:
            raise CommitError("approval hashes do not match the proposed versions; review the proposal again")
        for v in p["versions"]:
            if not self.store.verify(v["id"]):
                raise CommitError(f"{v['logical_key']} v{v['version']} changed in storage after it was proposed")
            if self.store.working_drift(v["artifact_id"]):
                raise CommitError(f"{v['logical_key']}: the working file was edited outside StoryForge; "
                                  "run `python -m storyforge sync` first so that edit becomes a version")
        with self.db.tx():
            touched = []
            for v in p["versions"]:
                a = self.store.artifact(v["artifact_id"])
                if a["current_version_id"]:
                    self.db.exec("UPDATE artifact_versions SET status='superseded' WHERE id=?", a["current_version_id"])
                self.db.exec("UPDATE artifact_versions SET status='committed' WHERE id=?", v["id"])
                self.db.exec("UPDATE artifacts SET current_version_id=? WHERE id=?", v["id"], a["id"])
                self._approval(v, "approved", reviewer, comment)
                self.store.publish(v["id"])
                touched.append(a["id"])
                self.db.event("ARTIFACT_COMMITTED", p["project_id"], a["id"], version=v["version"],
                              version_id=v["id"], hash=v["content_hash"], reviewer=reviewer)
            self.db.exec("UPDATE proposals SET status='committed', decided_at=? WHERE id=?", now(), proposal_id)
            self._revision(p["project_id"], reviewer, p["summary"])
            affected = set(touched)
            for aid in touched:
                for old in self.db.all("SELECT id FROM artifact_versions WHERE artifact_id=?", aid):
                    affected.update(self._descendants([old["id"]], current_only=False))
            self.refresh_stale(sorted(affected))
        return self.get(proposal_id)

    def reject(self, proposal_id: str, reviewer: str, comment: str = "") -> dict:
        p = self.get(proposal_id)
        if not p:
            raise CommitError("no such proposal")
        if p["status"] not in ("open", "invalid"):
            raise CommitError(f"proposal is {p['status']}")
        with self.db.tx():
            for v in p["versions"]:
                self.db.exec("UPDATE artifact_versions SET status='rejected' WHERE id=?", v["id"])
                self._approval(v, "rejected", reviewer, comment)
            self.db.exec("UPDATE proposals SET status='rejected', decided_at=? WHERE id=?", now(), proposal_id)
            self.db.event("ARTIFACT_REJECTED", p["project_id"], proposal_id, reviewer=reviewer, comment=comment)
        return self.get(proposal_id)

    def _approval(self, v, decision, reviewer, comment):
        self.db.exec("INSERT INTO approvals(id, entity_type, entity_id, content_hash, decision, reviewer, comment,"
                     " created_at) VALUES (?,?,?,?,?,?,?,?)", new_id("apr"), "artifact_version", v["id"],
                     v["content_hash"], decision, reviewer, comment, now())

    def _revision(self, project_id, by, summary):
        n = (self.db.scalar("SELECT current_revision FROM projects WHERE id=?", project_id) or 0) + 1
        self.db.exec("INSERT INTO project_revisions(id, project_id, number, committed_by, summary, committed_at) "
                     "VALUES (?,?,?,?,?,?)", new_id("rev"), project_id, n, by, summary, now())
        self.db.exec("UPDATE projects SET current_revision=? WHERE id=?", n, project_id)
