"""12-factor settings: everything comes from env vars (STORYFORGE_*), with local defaults.

Local:  SQLite in <root>/.storyforge/studio.db, files in the repo, key in Keychain/.env.
GCP:    STORYFORGE_DATABASE_URL=postgresql+psycopg://..., STORYFORGE_STORAGE=gcs://bucket/prefix,
        STORYFORGE_SECRETS=gcp-secret-manager, STORYFORGE_QUEUE=cloud-tasks (adapters to add).
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def _f(name, default):
    return float(os.environ.get(name, default))


@dataclass
class Settings:
    root: Path = field(default_factory=lambda: Path(os.environ.get("STORYFORGE_ROOT", REPO_ROOT)).resolve())
    database_url: str = ""
    storage: str = ""            # "local" (default) | "gcs://bucket/prefix"
    secrets: str = ""            # "local" (Keychain, env, .env) | "gcp-secret-manager"
    queue: str = ""              # "db" (default) | "cloud-tasks"
    api_host: str = "127.0.0.1"
    api_port: int = 8765
    worker_concurrency: int = 4
    capability_limits: dict = field(default_factory=lambda: {"video": 2, "image": 2, "speech": 3, "music": 2, "vision": 2, "qa": 2})
    lease_seconds: int = 120
    # budgets in USD; month cap defaults to the Studio's TOON_BUDGET_EUR
    budget_job_usd: float = 0.0
    budget_episode_usd: float = 0.0
    budget_month_usd: float = 0.0
    confirm_paid_jobs: bool = True
    default_provider: str = ""   # model provider for agents without an explicit choice: google | mock
    series_slug: str = "sunny-pets"
    series_title: str = "Sunny Pets"

    def __post_init__(self):
        e = os.environ.get
        self.root = Path(self.root).resolve()
        self.database_url = self.database_url or e("STORYFORGE_DATABASE_URL") or \
            f"sqlite:///{self.root / '.storyforge' / 'studio.db'}"
        self.storage = self.storage or e("STORYFORGE_STORAGE", "local")
        self.secrets = self.secrets or e("STORYFORGE_SECRETS", "local")
        self.queue = self.queue or e("STORYFORGE_QUEUE", "db")
        self.api_host = e("STORYFORGE_API_HOST", self.api_host)
        self.api_port = int(e("STORYFORGE_API_PORT", self.api_port))
        self.worker_concurrency = int(e("STORYFORGE_WORKERS", self.worker_concurrency))
        self.lease_seconds = int(e("STORYFORGE_LEASE_SECONDS", self.lease_seconds))
        self.budget_job_usd = self.budget_job_usd or _f("STORYFORGE_BUDGET_JOB_USD", 2.0)
        self.budget_episode_usd = self.budget_episode_usd or _f("STORYFORGE_BUDGET_EPISODE_USD", 60.0)
        self.budget_month_usd = self.budget_month_usd or _f("STORYFORGE_BUDGET_MONTH_USD",
                                                            _f("TOON_BUDGET_EUR", 500) / 0.92)
        self.default_provider = self.default_provider or e("STORYFORGE_DEFAULT_PROVIDER", "google")
        self.confirm_paid_jobs = e("STORYFORGE_CONFIRM_PAID", "1" if self.confirm_paid_jobs else "0") != "0"

    @property
    def state_dir(self) -> Path:
        return self.root / ".storyforge"
