"""Import the existing repo (bible, cast, locations, episodes) as committed v1 artifacts with lineage,
and `sync` later edits made outside StoryForge (legacy Studio/pipeline) as proposals to review.

Idempotent: running it again only adds what is new.
"""
from __future__ import annotations

import re
from pathlib import PurePosixPath

from .contracts import AgentResult, ProposedArtifact
from .store import ArtifactStore, parse_content, sha256_content

MEDIA = {  # episode subfolder -> (artifact type, file suffixes)
    "keyframes": ("keyframe", {".png", ".jpg", ".jpeg"}),
    "clips": ("clip", {".mp4", ".mov"}),
    "audio": ("dialogue_line", {".wav", ".mp3"}),
    "music": ("music_cue", {".mp3", ".wav"}),
    "final": ("final_render", {".mp4", ".srt"}),
}
SKIP_DIRS = {"takes", "versions", "_tmp"}
IMPORTER = "import"


def _ver_num(key: str) -> int:
    m = re.search(r"_v(\d+)\.", key)
    return int(m.group(1)) if m else 0


class Importer:
    def __init__(self, store: ArtifactStore, series_slug: str = "sunny-pets", series_title: str = "Sunny Pets"):
        self.store = store
        self.blobs = store.blobs
        self.series_slug, self.series_title = series_slug, series_title
        self.report = {"created": [], "skipped": 0}

    # ---------------------------------------------------------------- helpers
    def _content(self, pid, type_, key, working_key, inputs=()):
        a = self.store.ensure_artifact(pid, type_, key, working_key)
        if a["current_version_id"]:
            self.report["skipped"] += 1
            return self.store.current(a["id"])
        content = parse_content(working_key, self.blobs.read(working_key))
        v = self.store.add_version(a["id"], content=content, inputs=[i["id"] for i in inputs if i],
                                   status="committed", agent_id=IMPORTER)
        self._approve(v)
        self.report["created"].append(key)
        return v

    def _file(self, pid, type_, key, blob_keys: list[str], inputs=()):
        """blob_keys oldest -> newest; the newest is the working key and the committed version."""
        a = self.store.ensure_artifact(pid, type_, key, blob_keys[-1])
        if a["current_version_id"]:
            self.report["skipped"] += 1
            return self.store.current(a["id"])
        v = None
        for i, bk in enumerate(blob_keys):
            last = i == len(blob_keys) - 1
            v = self.store.add_version(a["id"], in_place_key=bk, inputs=[x["id"] for x in inputs if x],
                                       status="committed" if last else "superseded", agent_id=IMPORTER,
                                       params={"imported_from": bk})
            if last:
                self._approve(v)
        self.report["created"].append(key)
        return v

    def _approve(self, v):
        from .db import new_id, now
        self.store.db.exec("INSERT INTO approvals(id, entity_type, entity_id, content_hash, decision, reviewer, comment,"
                           " created_at) VALUES (?,?,?,?,?,?,?,?)", new_id("apr"), "artifact_version", v["id"],
                           v["content_hash"], "approved", IMPORTER, "imported existing approved asset", now())

    # ---------------------------------------------------------------- run
    def run(self) -> dict:
        s = self.store
        series = s.ensure_project("series", self.series_slug, self.series_title)
        style = self._content(series, "style_bible", "bible.style", "bible/style.yaml") \
            if self.blobs.exists("bible/style.yaml") else None

        chars, specs = {}, {}
        for ck in self.blobs.list("characters"):
            p = PurePosixPath(ck)
            if p.name == "character.yaml" and len(p.parts) == 3:
                cid = p.parts[1]
                specs[cid] = self._content(series, "character_spec", f"character.{cid}.spec", ck)
                sheets = sorted((k for k in self.blobs.list(f"characters/{cid}")
                                 if re.match(r".*/sheet_v\d+\.png$", k) and "/versions/" not in k), key=_ver_num)
                if sheets:
                    chars[cid] = self._file(series, "character_sheet", f"character.{cid}.sheet", sheets,
                                            [specs[cid], style])
        plates = {}
        for lk in self.blobs.list("locations"):
            p = PurePosixPath(lk)
            if p.name == "location.yaml" and len(p.parts) == 3:
                lid = p.parts[1]
                spec = self._content(series, "location_spec", f"location.{lid}.spec", lk)
                ps = sorted((k for k in self.blobs.list(f"locations/{lid}")
                             if re.match(r".*/plate_v\d+\.png$", k) and "/versions/" not in k), key=_ver_num)
                if ps:
                    plates[lid] = self._file(series, "location_plate", f"location.{lid}.plate", ps, [spec, style])

        eps = sorted({PurePosixPath(k).parts[1] for k in self.blobs.list("episodes")
                      if len(PurePosixPath(k).parts) >= 3})
        for slug in eps:
            self._episode(series, slug, style, chars, specs, plates)
        return self.report

    def _episode(self, series, slug, style, chars, specs, plates):
        s = self.store
        base = f"episodes/{slug}"
        if self.blobs.exists(f"{base}/episode.yaml"):
            skey, stype = f"{base}/episode.yaml", "episode_script"
        elif self.blobs.exists(f"{base}/script.yaml"):
            skey, stype = f"{base}/script.yaml", "legacy_script"
        else:
            return
        data = parse_content(skey, self.blobs.read(skey)) or {}
        pid = s.ensure_project("episode", slug, data.get("title") or slug, series_id=series)
        script = self._content(pid, stype, f"episode.{slug}.script", skey, [style])

        shots = {}
        if stype == "episode_script":
            for sc in data.get("scenes", []):
                for sh in sc.get("shots", []):
                    shots[sh["id"]] = (sh.get("characters", []), sc.get("location"))
        else:
            for sh in data.get("shots", []):
                shots[sh["id"]] = (sh.get("characters", []), None)

        made = {}
        for folder, (atype, sufs) in MEDIA.items():
            for k in self.blobs.list(f"{base}/{folder}"):
                p = PurePosixPath(k)
                if p.suffix.lower() not in sufs or SKIP_DIRS & set(p.parts) or p.stem.endswith("_last"):
                    continue
                stem = p.stem
                inputs, typ = [script], atype
                if folder == "keyframes":
                    if stem == "plate":
                        typ, inputs = "episode_plate", [script, style]
                    else:
                        cs, loc = shots.get(stem, ([], None))
                        inputs += [chars.get(c) for c in cs]
                        inputs.append(plates.get(loc) if loc else made.get(("keyframes", "plate")))
                elif folder == "clips":
                    inputs = [made.get(("keyframes", stem)) or script]
                elif folder == "audio":
                    who = stem.rsplit("_", 1)[-1]
                    inputs = [script, specs.get(who) if who in specs else style]
                elif folder == "final":
                    if p.suffix == ".mp4":
                        inputs = [v for (f, _), v in made.items() if f in ("clips", "audio", "music")] or [script]
                    else:
                        typ = "subtitles"
                made[(folder, stem if p.suffix != ".srt" else stem + ".srt")] = self._file(
                    pid, typ, f"episode.{slug}.{folder}.{p.name}", [k], inputs)

    # ---------------------------------------------------------------- sync (edits made outside StoryForge)
    def sync(self, proposals) -> list[dict]:
        """Turn working files changed by the legacy Studio into proposals (never silent commits)."""
        out = []
        for a in self.store.db.all("SELECT * FROM artifacts WHERE working_key IS NOT NULL AND current_version_id IS NOT NULL"):
            if not self.store.working_drift(a["id"]):
                continue
            open_same = self.store.db.one(
                "SELECT p.id FROM proposals p JOIN proposal_versions pv ON pv.proposal_id=p.id "
                "JOIN artifact_versions v ON v.id=pv.version_id WHERE p.status='open' AND v.artifact_id=? "
                "AND p.agent_id='legacy_studio'", a["id"])
            if open_same:
                continue
            cur = self.store.current(a["id"])
            wk = a["working_key"]
            if cur["blob_key"]:
                # capture the edited bytes as a new proposed version, then put the committed bytes back
                v = self.store.add_version(a["id"], data=self.blobs.read(wk), suffix=PurePosixPath(wk).suffix,
                                           inputs=[i["id"] for i in self.store.inputs_of(cur["id"])],
                                           agent_id="legacy_studio")
                if cur["blob_key"] == wk:
                    self._rescue_from_takes(a, cur)
                    cur = self.store.current(a["id"])
                if cur["blob_key"] != wk and self.blobs.exists(cur["blob_key"]):
                    self.blobs.copy(cur["blob_key"], wk, overwrite=True)
            else:
                content = parse_content(wk, self.blobs.read(wk))
                if sha256_content(content) == cur["content_hash"]:
                    continue
                v = self.store.add_version(a["id"], content=content, agent_id="legacy_studio",
                                           inputs=[i["id"] for i in self.store.inputs_of(cur["id"])])
            res = AgentResult(status="PROPOSED", summary=f"Edited outside StoryForge: {a['logical_key']}",
                              proposed_artifacts=[ProposedArtifact(artifact_type=a["type"], logical_key=a["logical_key"])])
            out.append(proposals.create(a["project_id"], res, [v["id"]], agent_id="legacy_studio"))
        return out

    def _rescue_from_takes(self, a, cur):
        """The legacy Studio overwrote an in-place v1 but keeps the old take in takes/: recover it by hash."""
        wk = PurePosixPath(a["working_key"])
        for k in self.blobs.list((wk.parent / "takes").as_posix()):
            if PurePosixPath(k).stem.startswith(wk.stem) and self.blobs.sha256(k) == cur["content_hash"]:
                dest = self.store._version_key(a, cur["version"], wk.suffix)
                if not self.blobs.exists(dest):
                    self.blobs.copy(k, dest)
                self.store.db.exec("UPDATE artifact_versions SET blob_key=? WHERE id=?", dest, cur["id"])
                return True
        self.store.db.event("VERSION_BYTES_MISSING", a["project_id"], a["id"], version=cur["version"],
                            note="working file overwritten outside StoryForge and no matching take found")
        return False
