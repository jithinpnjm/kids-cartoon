"""Model registry (blueprint 7): capability profiles, discovery, per-agent model choice."""
from __future__ import annotations

import json
from pathlib import Path

import yaml

from .contracts import ModelSelectionRequest
from .db import DB, dumps, now

PROFILES = Path(__file__).with_name("models.yaml")


class ModelError(RuntimeError):
    pass


class ModelRegistry:
    def __init__(self, db: DB, profiles_path: Path = PROFILES):
        self.db = db
        self.load(profiles_path)

    def load(self, path: Path):
        data = yaml.safe_load(Path(path).read_text())["models"]
        with self.db.tx():
            for mid, p in data.items():
                row = self.db.one("SELECT model_id FROM model_profiles WHERE model_id=?", mid)
                vals = (p["provider"], p.get("api_version", "v1beta"),
                        dumps({"capabilities": p["capabilities"], "constraints": p.get("constraints", {}),
                              "default_for": p.get("default_for", []),
                              "preferred_for_agents": p.get("preferred_for_agents", []),
                              "check_role": p.get("check_role"),
                              "notes": p.get("notes", "")}),
                        1 if p.get("preview") else 0, dumps(p.get("price", {})))
                if row:
                    self.db.exec("UPDATE model_profiles SET provider=?, api_version=?, capabilities_json=?, preview=?,"
                                 " price_json=? WHERE model_id=?", *vals, mid)
                else:
                    self.db.exec("INSERT INTO model_profiles(model_id, provider, api_version, capabilities_json, preview,"
                                 " price_json, status) VALUES (?,?,?,?,?,?,?)", mid, *vals,
                                 "available" if p["provider"] == "mock" else "unverified")

    # ---------------------------------------------------------------- read
    def _row(self, r: dict) -> dict:
        caps = json.loads(r.pop("capabilities_json"))
        r["capabilities"], r["constraints"] = caps["capabilities"], caps.get("constraints", {})
        r["default_for"] = caps.get("default_for", [])
        r["preferred_for_agents"] = caps.get("preferred_for_agents", [])
        r["profile_notes"] = caps.get("notes", "")
        r["check_role"] = caps.get("check_role")
        r["price"] = json.loads(r.pop("price_json"))
        r["preview"] = bool(r["preview"])
        return r

    def get(self, model_id: str) -> dict | None:
        r = self.db.one("SELECT * FROM model_profiles WHERE model_id=?", model_id)
        return self._row(r) if r else None

    def list(self) -> list[dict]:
        return [self._row(r) for r in self.db.all("SELECT * FROM model_profiles ORDER BY provider, model_id")]

    # ---------------------------------------------------------------- discovery
    def discover(self, provider: str, available_ids: list[str]) -> dict:
        """Mark profiles of `provider` available/missing from the provider's live model list."""
        ids = set(available_ids)
        found, missing = [], []
        with self.db.tx():
            for m in self.db.all("SELECT model_id FROM model_profiles WHERE provider=?", provider):
                ok = m["model_id"] in ids
                (found if ok else missing).append(m["model_id"])
                self.db.exec("UPDATE model_profiles SET status=?, last_verified_at=?, discovered_at=COALESCE("
                             "discovered_at, ?) WHERE model_id=?", "available" if ok else "missing", now(), now(),
                             m["model_id"])
        return {"available": found, "missing": missing, "unprofiled": sorted(ids - set(found) - set(missing))}

    # ---------------------------------------------------------------- selection
    def candidates(self, req: ModelSelectionRequest) -> list[dict]:
        out = []
        for m in self.list():
            if req.required_capability not in m["capabilities"]:
                continue
            if m["status"] == "missing" or (m["preview"] and not req.allow_preview):
                continue
            if req.preferred_provider and m["provider"] not in (req.preferred_provider, "mock", "local"):
                continue
            mx = m["constraints"].get("max_duration_seconds")
            if mx and req.constraints.get("max_duration_seconds", 0) > mx:
                continue
            out.append(m)
        out.sort(key=lambda m: (m["model_id"] != req.preferred_model, m["provider"] == "mock",
                                req.required_capability not in m["default_for"], m["preview"]))
        return out

    def preferred_for(self, agent_id: str) -> str | None:
        for m in self.list():
            if agent_id in m["preferred_for_agents"] and m["status"] != "missing":
                return m["model_id"]
        return None

    def for_check(self, role: str) -> dict | None:
        """The validator for a tier: 'quick' (routine per-item checks) or 'strong' (escalations, final QA)."""
        for m in self.list():
            if m.get("check_role") == role and m["status"] != "missing":
                return m
        return None

    def why_not(self, model_id: str, capability: str) -> str | None:
        m = self.get(model_id)
        if not m:
            return f"unknown model {model_id}"
        if capability not in m["capabilities"]:
            return f"{model_id} lacks capability {capability}"
        if m["status"] == "missing":
            return f"{model_id} is not available on this account (last checked {m['last_verified_at']})"
        return None

    # ---------------------------------------------------------------- pricing
    def price(self, model_id: str, kind: str, units: float, extra: dict | None = None) -> float:
        m = self.get(model_id)
        p = (m or {}).get("price", {})
        if not p:
            return 0.0
        if "per_mtok_in" in p:  # token-priced; before a call (no token counts) use the per-call estimate
            x = extra or {}
            if "input_tokens" not in x:
                return round(p.get("estimate_per_call", 0.05), 6)
            return round((x["input_tokens"] * p["per_mtok_in"] + x.get("output_tokens", 0) * p["per_mtok_out"]) / 1e6, 6)
        if "per_call" in p:
            return round(p["per_call"] * max(1, units if kind in ("llm", "qa", "music") else 1), 6)
        if "per_image" in p:
            return round(p["per_image"] * units, 6)
        if "per_second" in p:
            ps = p["per_second"]
            if isinstance(ps, dict):
                ps = ps.get((extra or {}).get("resolution", "720p"), max(ps.values()))
            return round(ps * max(units, p.get("min_seconds", 0)), 6)
        return 0.0
