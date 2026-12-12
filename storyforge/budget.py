"""Budget guard (blueprint 13.2) on top of the existing ledger.csv.

ledger.csv stays the single record of real spend (the legacy Studio writes it too).
Caps: per job, per episode, per calendar month (USD). Queued/running paid jobs count as
reserved spend so parallel work cannot overshoot a cap.
"""
from __future__ import annotations

import csv
import datetime as dt
from dataclasses import dataclass
from pathlib import Path

from .db import DB


@dataclass
class BudgetCheck:
    ok: bool
    reason: str = ""
    month_spent: float = 0.0
    month_reserved: float = 0.0
    episode_spent: float = 0.0


class BudgetGuard:
    def __init__(self, db: DB, ledger_path: Path, job_cap: float, episode_cap: float, month_cap: float):
        self.db = db
        self.ledger_path = Path(ledger_path)
        self.job_cap, self.episode_cap, self.month_cap = job_cap, episode_cap, month_cap

    def rows(self) -> list[dict]:
        if not self.ledger_path.exists():
            return []
        with self.ledger_path.open() as fh:
            return list(csv.DictReader(fh))

    def month_spent(self, month: str | None = None) -> float:
        m = month or dt.date.today().strftime("%Y-%m")
        return round(sum(float(r.get("usd") or 0) for r in self.rows() if (r.get("time") or "").startswith(m)), 4)

    def episode_spent(self, episode_slug: str) -> float:
        tag = f"episodes/{episode_slug}/"
        return round(sum(float(r.get("usd") or 0) for r in self.rows() if tag in (r.get("asset") or "")), 4)

    def reserved(self, project_id: str | None = None) -> float:
        q = "SELECT COALESCE(SUM(estimated_cost_usd),0) FROM jobs WHERE status IN ('queued','running')"
        return float(self.db.scalar(q + " AND project_id=?", project_id) if project_id else self.db.scalar(q))

    def check(self, estimate: float, episode_slug: str | None = None, project_id: str | None = None,
              already_reserved: float = 0.0) -> BudgetCheck:
        ms, mr = self.month_spent(), self.reserved() - already_reserved
        es = self.episode_spent(episode_slug) if episode_slug else 0.0
        er = (self.reserved(project_id) - already_reserved) if project_id else 0.0
        b = BudgetCheck(True, "", ms, mr, es)
        if estimate > self.job_cap:
            b.ok, b.reason = False, f"job estimate ${estimate:.2f} exceeds the per-job cap ${self.job_cap:.2f}"
        elif ms + mr + estimate > self.month_cap:
            b.ok, b.reason = False, (f"month cap ${self.month_cap:.2f} would be exceeded "
                                     f"(spent ${ms:.2f} + queued ${mr:.2f} + this ${estimate:.2f})")
        elif episode_slug and es + er + estimate > self.episode_cap:
            b.ok, b.reason = False, (f"episode cap ${self.episode_cap:.2f} would be exceeded "
                                     f"(spent ${es:.2f} + queued ${er:.2f} + this ${estimate:.2f})")
        return b

    def summary(self) -> dict:
        return {"month_spent_usd": self.month_spent(), "month_reserved_usd": round(self.reserved(), 4),
                "caps": {"job_usd": self.job_cap, "episode_usd": self.episode_cap, "month_usd": round(self.month_cap, 2)}}
