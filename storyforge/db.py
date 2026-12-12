"""Database: SQLAlchemy 2 Core schema + a small query helper.

SQLite locally (`.storyforge/studio.db`, WAL), Postgres on GCP (Cloud SQL): the schema uses
only portable types (JSON stored as TEXT, timestamps as ISO-8601 UTC TEXT which sort correctly).
Schema changes go through Alembic (storyforge/migrations); `DB.migrate()` runs `upgrade head`.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import threading
import uuid
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import (Column, Float, ForeignKey, Index, Integer, MetaData, String, Table, Text,
                        UniqueConstraint, create_engine, event, text)
from sqlalchemy.engine import Connection, Engine


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds")


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:16]}"


def dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, default=str)


metadata = MetaData()
ID = lambda: String(40)  # noqa: E731

Table("projects", metadata,
      Column("id", ID(), primary_key=True),
      Column("kind", String(16), nullable=False),            # series | episode
      Column("slug", String(120), nullable=False, unique=True),
      Column("title", Text, nullable=False),
      Column("series_id", ID(), ForeignKey("projects.id")),
      Column("settings_json", Text, nullable=False, server_default="{}"),
      Column("current_revision", Integer, nullable=False, server_default="0"),
      Column("created_at", String(40), nullable=False))

Table("project_revisions", metadata,
      Column("id", ID(), primary_key=True),
      Column("project_id", ID(), ForeignKey("projects.id"), nullable=False),
      Column("number", Integer, nullable=False),
      Column("committed_by", Text, nullable=False),
      Column("summary", Text, nullable=False),
      Column("committed_at", String(40), nullable=False),
      UniqueConstraint("project_id", "number"))

Table("artifacts", metadata,
      Column("id", ID(), primary_key=True),
      Column("project_id", ID(), ForeignKey("projects.id"), nullable=False),
      Column("type", String(40), nullable=False),
      Column("logical_key", String(255), nullable=False, unique=True),
      Column("working_key", String(512)),                    # storage key the committed version is published to
      Column("current_version_id", ID()),
      Column("stale", Integer, nullable=False, server_default="0"),
      Column("stale_reason", Text),
      Column("created_at", String(40), nullable=False),
      Index("ix_artifacts_project", "project_id", "type"))

Table("artifact_versions", metadata,
      Column("id", ID(), primary_key=True),
      Column("artifact_id", ID(), ForeignKey("artifacts.id"), nullable=False),
      Column("version", Integer, nullable=False),
      Column("status", String(16), nullable=False),          # proposed | committed | superseded | rejected
      Column("blob_key", String(512)),                       # storage key of the immutable bytes
      Column("mime", String(80)),
      Column("size_bytes", Integer),
      Column("content_json", Text),
      Column("content_hash", String(64), nullable=False),
      Column("agent_id", String(60)),
      Column("execution_id", ID()),
      Column("provider", String(40)),
      Column("model_id", String(120)),
      Column("prompt_version", String(80)),
      Column("prompt_hash", String(64)),
      Column("params_json", Text, nullable=False, server_default="{}"),
      Column("usage_json", Text, nullable=False, server_default="{}"),
      Column("cost_usd", Float, nullable=False, server_default="0"),
      Column("created_at", String(40), nullable=False),
      UniqueConstraint("artifact_id", "version"))

Table("version_inputs", metadata,
      Column("child_version_id", ID(), ForeignKey("artifact_versions.id"), primary_key=True),
      Column("parent_version_id", ID(), ForeignKey("artifact_versions.id"), primary_key=True),
      Column("role", String(40), nullable=False, server_default="input"),
      Index("ix_inputs_parent", "parent_version_id"))

Table("proposals", metadata,
      Column("id", ID(), primary_key=True),
      Column("project_id", ID(), ForeignKey("projects.id"), nullable=False),
      Column("job_id", ID()),
      Column("execution_id", ID()),
      Column("agent_id", String(60)),
      Column("summary", Text, nullable=False),
      Column("status", String(16), nullable=False),          # open | committed | rejected | invalid
      Column("result_json", Text, nullable=False),
      Column("impact_json", Text, nullable=False, server_default="{}"),
      Column("created_at", String(40), nullable=False),
      Column("decided_at", String(40)))

Table("proposal_versions", metadata,
      Column("proposal_id", ID(), ForeignKey("proposals.id"), primary_key=True),
      Column("version_id", ID(), ForeignKey("artifact_versions.id"), primary_key=True))

Table("approvals", metadata,
      Column("id", ID(), primary_key=True),
      Column("entity_type", String(40), nullable=False),
      Column("entity_id", ID(), nullable=False),
      Column("content_hash", String(64), nullable=False),
      Column("decision", String(16), nullable=False),        # approved | rejected | waived
      Column("reviewer", Text, nullable=False),
      Column("comment", Text),
      Column("created_at", String(40), nullable=False))

Table("agent_executions", metadata,
      Column("id", ID(), primary_key=True),
      Column("job_id", ID()),
      Column("agent_id", String(60), nullable=False),
      Column("model_profile_json", Text, nullable=False, server_default="{}"),
      Column("prompt_version", String(80)),
      Column("prompt_hash", String(64)),
      Column("input_fingerprint", String(64)),
      Column("status", String(16), nullable=False),
      Column("usage_json", Text, nullable=False, server_default="{}"),
      Column("cost_usd", Float, nullable=False, server_default="0"),
      Column("error_json", Text),
      Column("started_at", String(40), nullable=False),
      Column("finished_at", String(40)))

Table("model_profiles", metadata,
      Column("model_id", String(120), primary_key=True),
      Column("provider", String(40), nullable=False),
      Column("api_version", String(20), nullable=False),
      Column("capabilities_json", Text, nullable=False),
      Column("preview", Integer, nullable=False, server_default="0"),
      Column("status", String(16), nullable=False, server_default="unverified"),  # unverified|available|missing
      Column("price_json", Text, nullable=False, server_default="{}"),
      Column("notes", Text),
      Column("discovered_at", String(40)),
      Column("last_verified_at", String(40)))

Table("agent_settings", metadata,
      Column("agent_id", String(60), primary_key=True),
      Column("enabled", Integer, nullable=False, server_default="1"),
      Column("model_id", String(120)),
      Column("updated_at", String(40), nullable=False))

Table("jobs", metadata,
      Column("id", ID(), primary_key=True),
      Column("project_id", ID(), ForeignKey("projects.id")),
      Column("agent_id", String(60), nullable=False),
      Column("payload_json", Text, nullable=False, server_default="{}"),
      # awaiting_confirmation | queued | running | succeeded | failed | blocked | cancelled
      Column("status", String(24), nullable=False),
      Column("priority", Integer, nullable=False, server_default="0"),
      Column("attempt", Integer, nullable=False, server_default="0"),
      Column("max_attempts", Integer, nullable=False, server_default="3"),
      Column("idempotency_key", String(200), unique=True),
      Column("capability", String(40)),
      Column("estimated_cost_usd", Float, nullable=False, server_default="0"),
      Column("cost_confirmed", Integer, nullable=False, server_default="0"),
      Column("lease_owner", String(80)),
      Column("lease_expires_at", String(40)),
      Column("scheduled_at", String(40), nullable=False),
      Column("started_at", String(40)),
      Column("completed_at", String(40)),
      Column("proposal_id", ID()),
      Column("error_json", Text),
      Column("created_at", String(40), nullable=False),
      Index("ix_jobs_status", "status", "scheduled_at"))

Table("job_deps", metadata,
      Column("job_id", ID(), ForeignKey("jobs.id"), primary_key=True),
      Column("depends_on", ID(), ForeignKey("jobs.id"), primary_key=True))

Table("events", metadata,
      Column("seq", Integer, primary_key=True, autoincrement=True),
      Column("type", String(40), nullable=False),
      Column("project_id", ID()),
      Column("entity_id", ID()),
      Column("data_json", Text, nullable=False, server_default="{}"),
      Column("created_at", String(40), nullable=False),
      Index("ix_events_type", "type"))

Table("cost_ledger", metadata,
      Column("id", ID(), primary_key=True),
      Column("execution_id", ID()),
      Column("project_id", ID()),
      Column("provider", String(40), nullable=False),
      Column("model_id", String(120), nullable=False),
      Column("kind", String(20), nullable=False),
      Column("units", Float, nullable=False, server_default="0"),
      Column("estimated_usd", Float, nullable=False, server_default="0"),
      Column("actual_usd", Float, nullable=False, server_default="0"),
      Column("asset", Text),
      Column("created_at", String(40), nullable=False))

_QMARK = re.compile(r"\?")


def _named(sql: str, args) -> tuple[str, dict]:
    """Write SQL with `?` placeholders (readable); convert to SQLAlchemy named binds."""
    i = iter(range(len(args)))
    return _QMARK.sub(lambda _: f":p{next(i)}", sql), {f"p{k}": v for k, v in enumerate(args)}


def make_engine(url: str) -> Engine:
    if url.startswith("sqlite"):
        path = url.split("sqlite:///", 1)[-1]
        if path and path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        eng = create_engine(url, connect_args={"timeout": 30, "check_same_thread": False})

        @event.listens_for(eng, "connect")
        def _pragmas(dbapi_conn, _):
            dbapi_conn.isolation_level = None  # we issue BEGIN ourselves (IMMEDIATE = take the write lock)
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL")
            cur.execute("PRAGMA foreign_keys=ON")
            cur.execute("PRAGMA busy_timeout=30000")
            cur.close()

        @event.listens_for(eng, "begin")
        def _begin(conn):
            conn.exec_driver_sql("BEGIN IMMEDIATE")
        return eng
    return create_engine(url, pool_pre_ping=True)


class DB:
    def __init__(self, url: str, migrate: bool = True):
        self.url = url
        self.engine = make_engine(url)
        self._local = threading.local()
        if migrate:
            self.migrate()

    # -- transactions: tx() joins an outer tx on the same thread
    @contextmanager
    def tx(self):
        cur: Connection | None = getattr(self._local, "conn", None)
        if cur is not None:
            yield cur
            return
        with self.engine.begin() as c:
            self._local.conn = c
            try:
                yield c
            finally:
                self._local.conn = None

    def exec(self, sql: str, *args):
        """Run a statement for its side effects; returns rowcount. Rows are fetched inside the
        transaction by one()/all()/scalar() (a result must never outlive its connection)."""
        q, p = _named(sql, args)
        with self.tx() as c:
            return c.execute(text(q), p).rowcount

    def _fetch(self, sql: str, args, how):
        q, p = _named(sql, args)
        with self.tx() as c:
            return how(c.execute(text(q), p))

    def one(self, sql: str, *args) -> dict | None:
        r = self._fetch(sql, args, lambda res: res.mappings().first())
        return dict(r) if r else None

    def all(self, sql: str, *args) -> list[dict]:
        return self._fetch(sql, args, lambda res: [dict(r) for r in res.mappings().all()])

    def scalar(self, sql: str, *args):
        return self._fetch(sql, args, lambda res: res.scalar())

    def event(self, type_: str, project_id=None, entity_id=None, **data):
        self.exec("INSERT INTO events(type, project_id, entity_id, data_json, created_at) VALUES (?,?,?,?,?)",
                  type_, project_id, entity_id, dumps(data), now())

    # -- schema
    def migrate(self):
        from alembic import command
        from alembic.config import Config
        cfg = Config()
        cfg.set_main_option("script_location", str(Path(__file__).parent / "migrations"))
        cfg.set_main_option("sqlalchemy.url", self.url.replace("%", "%%"))
        cfg.attributes["connection"] = None
        with self.engine.begin() as c:
            cfg.attributes["connection"] = c
            command.upgrade(cfg, "head")

    def dispose(self):
        self.engine.dispose()
