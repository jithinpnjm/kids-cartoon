"""Sunny Pets Studio: you direct, the AI renders.

Run:  streamlit run studio/app.py      (from the repo root)
Nothing is generated until you press a button. Every button shows its cost.
"""
from __future__ import annotations

import datetime as dt
import re

import pandas as pd
import streamlit as st

import toonlib as T

st.set_page_config(page_title="Sunny Pets Studio", layout="wide", page_icon="🐼")

STEPS = ["1 · Idea & notes", "2 · Script", "3 · Cast & places", "4 · Storyboard", "5 · Voices",
         "6 · Music", "7 · Animate", "8 · Edit & render", "Costs"]


def money(usd):
    return f"${usd:.2f}"


def run(label, usd, fn, *a, key=None, **kw):
    """A cost-gated button: shows the estimate, runs fn, reports errors."""
    if st.button(f"{label}  ·  ~{money(usd)}", key=key or f"{label}-{a}"):
        with st.spinner(f"{label}…"):
            try:
                fn(*a, **kw)
                st.toast(f"Done: {label}")
                st.rerun()
            except Exception as e:  # noqa: BLE001
                st.error(f"{label} failed: {e}")


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:40]


# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.title("🐼 Sunny Pets Studio")
    eps = T.episodes()
    with st.expander("New episode"):
        nt = st.text_input("Title", key="new_title")
        if st.button("Create") and nt:
            eid = f"ep{len(eps) + 1:02d}-{slug(nt)}"
            T.new_ep(eid, nt)
            st.session_state["ep"] = eid
            st.rerun()
    if not eps:
        st.info("Create your first episode above.")
        st.stop()
    ep = st.selectbox("Episode", eps, index=eps.index(st.session_state.get("ep", eps[-1]))
                      if st.session_state.get("ep") in eps else len(eps) - 1)
    st.session_state["ep"] = ep
    step = st.radio("Step", STEPS, key="step")
    spent = T.month_spend_usd() * T.USD_TO_EUR
    st.metric("Spent this month", f"€{spent:.2f}", f"of €{T.MONTHLY_BUDGET_EUR:.0f}")
    st.progress(min(1.0, spent / T.MONTHLY_BUDGET_EUR))
    st.caption(f"This episode so far: {money(T.episode_spend_usd(ep))}")

e = T.load_ep(ep)
cast = T.characters()
places = T.locations()
cast_ids = list(cast)
who_opts = ["narrator", *cast_ids]


def save():
    T.save_ep(ep, e)


# ------------------------------------------------------------------ 1 idea
if step == STEPS[0]:
    st.header(f"Idea & director's notes · {e['title']}")
    c1, c2 = st.columns([3, 2])
    with c1:
        e["title"] = st.text_input("Title", e.get("title", ""))
        e["idea"] = st.text_area("Your idea: what happens, in your words", e.get("idea", ""), height=160,
                                 placeholder="Bobo loses his red bandana at the beach. Everyone searches. Pip finds it in the sandcastle...")
        e["lesson"] = st.text_input("Lesson for kids", e.get("lesson", ""), placeholder="Helping friends feels good")
        e["logline"] = st.text_input("Logline (one sentence)", e.get("logline", ""))
        a, b, c = st.columns(3)
        e["target_seconds"] = a.number_input("Target length (s)", 15, 900, int(e.get("target_seconds", 180)), 15)
        e["resolution"] = b.selectbox("Render resolution", ["360p", "720p", "1080p"],
                                      ["360p", "720p", "1080p"].index(e.get("resolution", "720p")))
        e["aspect_ratio"] = c.selectbox("Format", ["16:9", "9:16"], ["16:9", "9:16"].index(e.get("aspect_ratio", "16:9")))
        if st.button("Save idea"):
            save(); st.toast("Saved")
    with c2:
        st.subheader("Director's thread")
        st.caption("Notes the writer must follow. Latest note wins.")
        for n in e.get("notes", []):
            st.markdown(f"**{n['time']}**  {n['text']}")
        note = st.text_area("Add a note", key="note", placeholder="Max should be the one who is scared of the waves, and Bruno comforts him.")
        if st.button("Add note") and note.strip():
            e.setdefault("notes", []).append({"time": dt.datetime.now().strftime("%d %b %H:%M"), "text": note.strip()})
            save(); st.rerun()
    st.divider()
    if e.get("scenes"):
        st.info("A script exists. Use step 2 to edit it, or revise it with a note there.")
    else:
        run("Write first script draft from my idea + notes", T.est("llm"), T.draft_script, ep, key="draft")

# ------------------------------------------------------------------ 2 script
elif step == STEPS[1]:
    st.header("Script · scenes and shots")
    est = T.episode_estimate(e)
    m1, m2, m3 = st.columns(3)
    m1.metric("Runtime", f"{T.episode_runtime(e):.0f} s", f"target {e.get('target_seconds')} s")
    m2.metric("Shots", sum(1 for _ in T.all_shots(e)))
    m3.metric("Est. cost, one take each", money(est["total_once"]))
    with st.expander("Ask the writer to change something (keeps the rest)"):
        ins = st.text_area("Instruction", placeholder="Make scene 2 shorter and give Pip a funny line when he finds the bandana.")
        if ins:
            run("Revise script", T.est("llm"), T.revise_script, ep, ins, key="revise")
    for si, sc in enumerate(e.get("scenes", [])):
        with st.expander(f"Scene {si + 1} · {sc.get('location', '?')} · {sc.get('description', '')[:70]}", expanded=si == 0):
            a, b = st.columns([1, 3])
            locs = list(places) or [sc.get("location", "beach")]
            if sc.get("location") not in locs:
                locs.append(sc.get("location"))
            sc["location"] = a.selectbox("Location", locs, locs.index(sc["location"]), key=f"loc{si}")
            sc["description"] = b.text_input("Scene description", sc.get("description", ""), key=f"desc{si}")
            for hi, sh in enumerate(sc.get("shots", [])):
                st.markdown(f"**{sh['id']}**")
                c = st.columns([1.2, 1.2, 0.7, 1, 2])
                sh["camera"] = c[0].selectbox("Camera", T.CAMERAS, T.CAMERAS.index(sh.get("camera", "medium"))
                                              if sh.get("camera") in T.CAMERAS else 1, key=f"cam{sh['id']}")
                sh["move"] = c[1].selectbox("Move", T.MOVES, T.MOVES.index(sh.get("move", "static"))
                                            if sh.get("move") in T.MOVES else 0, key=f"mv{sh['id']}")
                sh["seconds"] = c[2].number_input("Sec", 2, 10, int(sh.get("seconds", 5)), key=f"sec{sh['id']}")
                sh["transition"] = c[3].selectbox("From previous", T.TRANSITIONS,
                                                  T.TRANSITIONS.index(sh.get("transition", "cut")), key=f"tr{sh['id']}")
                sh["characters"] = c[4].multiselect("In frame", cast_ids, [x for x in sh.get("characters", []) if x in cast_ids],
                                                    key=f"ch{sh['id']}")
                sh["action"] = st.text_area("Action (what we see)", sh.get("action", ""), key=f"ac{sh['id']}", height=70)
                df = pd.DataFrame(sh.get("dialogue", []) or [], columns=["who", "text", "mode", "at"])
                df = st.data_editor(df, num_rows="dynamic", key=f"dl{sh['id']}", width='stretch',
                                    column_config={
                                        "who": st.column_config.SelectboxColumn("Who", options=who_opts, required=True),
                                        "text": st.column_config.TextColumn("Line", width="large"),
                                        "mode": st.column_config.SelectboxColumn("Mode", options=["native", "dub"], default="native",
                                                                                 help="native: speaks on camera (lip-sync). dub: voice-over"),
                                        "at": st.column_config.NumberColumn("Start (s)", default=0.3, help="for dub lines")})
                sh["dialogue"] = [{k: v for k, v in r.items() if pd.notna(v)} for r in df.to_dict("records") if r.get("text")]
                sh["sfx"] = st.text_input("Sound effects", sh.get("sfx", ""), key=f"sfx{sh['id']}")
                bc = st.columns(6)
                if bc[0].button("Delete shot", key=f"del{sh['id']}"):
                    sc["shots"].pop(hi); save(); st.rerun()
                if bc[1].button("Duplicate", key=f"dup{sh['id']}"):
                    new = dict(sh); new["id"] = f"{sh['id']}b"; new["approved"] = {"keyframe": False, "clip": False}
                    sc["shots"].insert(hi + 1, new); save(); st.rerun()
                st.divider()
            if st.button("+ Add shot", key=f"add{si}"):
                n = len(sc.setdefault("shots", [])) + 1
                sc["shots"].append({"id": f"sc{si + 1}_sh{n}", "camera": "medium", "move": "static", "seconds": 5,
                                    "transition": "cut", "characters": [], "action": "", "dialogue": [],
                                    "approved": {"keyframe": False, "clip": False}})
                save(); st.rerun()
    c = st.columns(3)
    if c[0].button("+ Add scene"):
        n = len(e.setdefault("scenes", [])) + 1
        e["scenes"].append({"id": f"sc{n}", "location": next(iter(places), "beach"), "description": "", "shots": []})
        save(); st.rerun()
    if c[1].button("💾 Save script", type="primary"):
        save(); st.toast("Script saved")

# ------------------------------------------------------------------ 3 cast & places
elif step == STEPS[2]:
    st.header("Cast & places · locked looks")
    st.caption("A locked character is never regenerated. To change a look on purpose: unlock, make sheet v2, approve, lock.")
    for cid, c in cast.items():
        with st.container(border=True):
            a, b = st.columns([2, 3])
            s = T.char_sheet(cid)
            if s:
                a.image(str(s), caption=s.name)
            else:
                a.warning("No sheet yet")
            b.subheader(f"{c['name']} {'🔒' if c.get('locked') else '🔓'}")
            c["desc"] = b.text_area("Look (used in every prompt)", c.get("desc", ""), key=f"cd{cid}",
                                    disabled=bool(c.get("locked")))
            v = c.setdefault("voice", {"tts": "Puck", "style": "cheerful"})
            vv = b.columns(2)
            v["tts"] = vv[0].selectbox("Voice", T.VOICES, T.VOICES.index(v.get("tts", "Puck")), key=f"cv{cid}")
            v["style"] = vv[1].text_input("Voice style", v.get("style", ""), key=f"cs{cid}")
            bb = b.columns(4)
            if bb[0].button("Save", key=f"csave{cid}"):
                T.save_character(cid, c); st.toast("Saved")
            if bb[1].button("Unlock" if c.get("locked") else "Lock", key=f"lock{cid}"):
                c["locked"] = not c.get("locked"); T.save_character(cid, c); st.rerun()
            pv = T.ROOT / f".cache/voice_{v['tts']}.wav"
            with bb[2]:
                run("Hear voice", T.est("tts", 3), lambda cid=cid, c=c, v=v: (T.save_character(cid, c), T.voice_preview(v["tts"], v["style"])),
                    key=f"hear{cid}")
            if pv.exists():
                b.audio(str(pv))
            if not c.get("locked"):
                with bb[3]:
                    run("New sheet version", T.est("image"), T.gen_sheet, cid, key=f"sheet{cid}")
    with st.expander("+ New character"):
        nid = st.text_input("id (lowercase)", key="nid")
        nn = st.text_input("Name", key="nn")
        nd = st.text_area("Look", key="nd")
        if st.button("Add character") and nid and nn and nd:
            T.save_character(slug(nid), {"id": slug(nid), "name": nn, "desc": nd, "locked": False,
                                         "voice": {"tts": "Puck", "style": "cheerful"}})
            st.rerun()
    st.subheader("Places")
    for lid, l in places.items():
        with st.container(border=True):
            a, b = st.columns([2, 3])
            p = T.loc_plate(lid)
            if p:
                a.image(str(p), caption=p.name)
            b.subheader(lid)
            l["desc"] = b.text_area("Description", l.get("desc", ""), key=f"ld{lid}")
            if b.button("Save", key=f"lsave{lid}"):
                T.save_location(lid, l)
            with b:
                run("New plate version", T.est("image"), T.gen_plate, lid, key=f"plate{lid}")
    with st.expander("+ New place"):
        lid = st.text_input("id", key="lid")
        ld = st.text_area("Description", key="ldesc")
        if st.button("Add place") and lid and ld:
            T.save_location(slug(lid), {"id": slug(lid), "desc": ld}); st.rerun()

# ------------------------------------------------------------------ 4 storyboard
elif step == STEPS[3]:
    st.header("Storyboard · one still per shot (cheap)")
    st.caption("Approve stills here before animating. Re-rolls cost $0.05 here instead of $0.35+ as video.")
    shots = list(T.all_shots(e))
    missing = [sh["id"] for _, sh in shots if not T.asset(ep, "keyframe", sh["id"]).exists()]
    if missing:
        def all_kf():
            for sid in missing:
                T.gen_keyframe(ep, sid)
        run(f"Draw all {len(missing)} missing stills", len(missing) * T.est("image"), all_kf, key="allkf")
    cols = st.columns(3)
    for k, (sc, sh) in enumerate(shots):
        with cols[k % 3].container(border=True):
            kf = T.asset(ep, "keyframe", sh["id"])
            st.markdown(f"**{sh['id']}** · {sh.get('camera')} · {sh.get('move')} · {sh.get('seconds')}s · _{sh.get('transition')}_")
            if kf.exists():
                st.image(str(kf))
            st.caption(sh.get("action", "")[:160])
            for dl in sh.get("dialogue", []):
                st.caption(f"🗣 {dl['who']}: {dl['text']}")
            appr = sh.setdefault("approved", {"keyframe": False, "clip": False})
            if kf.exists():
                ok = st.checkbox("Approved", appr.get("keyframe", False), key=f"ak{sh['id']}")
                if ok != appr.get("keyframe"):
                    appr["keyframe"] = ok; save()
            run("Redraw" if kf.exists() else "Draw", T.est("image"), T.gen_keyframe, ep, sh["id"], key=f"kf{sh['id']}")

# ------------------------------------------------------------------ 5 voices
elif step == STEPS[4]:
    st.header("Voices · hear every line before animating")
    st.caption("native lines: the animation model speaks them on camera (lip-sync); this take is your reference and the "
               "fallback. dub lines: this audio goes into the film.")
    lines = [(sh, i, dl) for _, sh in T.all_shots(e) for i, dl in enumerate(sh.get("dialogue", []))]
    todo = [(sh, i) for sh, i, dl in lines if not T.asset(ep, "line", sh["id"], i, dl["who"]).exists()]
    if todo:
        def all_lines():
            for sh, i in todo:
                T.gen_line(ep, sh["id"], i)
        run(f"Record all {len(todo)} missing lines", len(todo) * T.est("tts", 3), all_lines, key="alllines")
    for sh, i, dl in lines:
        p = T.asset(ep, "line", sh["id"], i, dl["who"])
        c = st.columns([1, 1, 4, 3, 1.5])
        c[0].markdown(f"`{sh['id']}`")
        c[1].markdown(f"**{dl['who']}** · {dl.get('mode', 'native')}")
        c[2].markdown(dl["text"])
        if p.exists():
            c[3].audio(str(p))
        with c[4]:
            run("Re-record" if p.exists() else "Record", T.est("tts", 3), T.gen_line, ep, sh["id"], i, key=f"ln{sh['id']}{i}")

# ------------------------------------------------------------------ 6 music
elif step == STEPS[5]:
    st.header("Music · cues and songs")
    shot_ids = [sh["id"] for _, sh in T.all_shots(e)]
    cues = e.setdefault("music", {}).setdefault("cues", [])
    for ci, cue in enumerate(cues):
        with st.container(border=True):
            c = st.columns([3, 1, 1, 1, 1])
            cue["prompt"] = c[0].text_area("Music prompt", cue.get("prompt", ""), key=f"mp{ci}", height=80)
            if shot_ids:
                cue["from"] = c[1].selectbox("From shot", shot_ids, shot_ids.index(cue["from"]) if cue.get("from") in shot_ids else 0, key=f"mf{ci}")
                cue["to"] = c[2].selectbox("To shot", shot_ids, shot_ids.index(cue["to"]) if cue.get("to") in shot_ids else len(shot_ids) - 1, key=f"mt{ci}")
            cue["model"] = c[3].selectbox("Model", ["lyria-3-clip-preview", "lyria-3.5"],
                                          0 if cue.get("model", "lyria-3-clip-preview") == "lyria-3-clip-preview" else 1,
                                          key=f"mm{ci}", help="clip: 30 s instrumental. 3.5: full song, can sing your lyrics")
            cue["volume"] = c[4].slider("Volume", 0.05, 0.6, float(cue.get("volume", 0.28)), key=f"mv{ci}")
            p = T.ep_dir(ep) / f"music/{cue['id']}.mp3"
            if p.exists():
                st.audio(str(p))
            b = st.columns(3)
            if b[0].button("Save", key=f"ms{ci}"):
                save(); st.toast("Saved")
            with b[1]:
                run("Regenerate" if p.exists() else "Generate", T.est("music", model=cue["model"]),
                    lambda ci=ci: (save(), T.gen_music(ep, cues[ci]["id"])), key=f"mg{ci}")
            if b[2].button("Remove cue", key=f"mr{ci}"):
                cues.pop(ci); save(); st.rerun()
    if st.button("+ Add music cue"):
        cues.append({"id": f"m{len(cues) + 1}", "prompt": "Instrumental only, no vocals. Happy gentle ukulele and xylophone, 100 bpm.",
                     "from": shot_ids[0] if shot_ids else None, "to": shot_ids[-1] if shot_ids else None, "volume": 0.28})
        save(); st.rerun()
    st.caption("Song with lyrics: choose lyria-3.5 and write e.g. 'Cheerful toddler song, female vocal. [Verse] ... [Chorus] ...'")

# ------------------------------------------------------------------ 7 animate
elif step == STEPS[6]:
    st.header("Animate · only approved stills")
    res = e.get("resolution", "720p")
    shots = list(T.all_shots(e))
    ready = [sh for _, sh in shots if sh.get("approved", {}).get("keyframe")]
    todo = [sh for sh in ready if not T.asset(ep, "clip", sh["id"]).exists()]
    st.caption(f"{len(ready)} of {len(shots)} stills approved · render resolution {res}. Use 360p for cheap tests (≈ $0.02/s).")
    if todo:
        def all_clips():
            for sh in todo:
                T.gen_clip(ep, sh["id"])
        run(f"Animate {len(todo)} approved shots", sum(T.est("video", sh["seconds"], res) for sh in todo), all_clips, key="allclips")
    cols = st.columns(2)
    for k, (sc, sh) in enumerate(shots):
        with cols[k % 2].container(border=True):
            st.markdown(f"**{sh['id']}** · {sh.get('camera')} · {sh.get('move')} · {sh['seconds']}s")
            clip = T.asset(ep, "clip", sh["id"])
            kf = T.asset(ep, "keyframe", sh["id"])
            if clip.exists():
                st.video(str(clip))
            elif kf.exists():
                st.image(str(kf))
            appr = sh.setdefault("approved", {})
            if not appr.get("keyframe"):
                st.warning("Still not approved yet (step 4)")
                continue
            if clip.exists():
                ok = st.checkbox("Approved", appr.get("clip", False), key=f"ac{sh['id']}")
                if ok != appr.get("clip"):
                    appr["clip"] = ok; save()
            qa = clip.with_suffix(".qa.txt")
            if qa.exists():
                (st.success if "PASS" in qa.read_text() else st.warning)(qa.read_text())
            b = st.columns(2)
            with b[0]:
                run("Re-animate" if clip.exists() else "Animate", T.est("video", sh["seconds"], res), T.gen_clip, ep, sh["id"], key=f"cl{sh['id']}")
            if clip.exists():
                with b[1]:
                    run("AI check", 0.005, T.qa_clip, ep, sh["id"], key=f"qa{sh['id']}")

# ------------------------------------------------------------------ 8 edit & render
elif step == STEPS[7]:
    st.header("Edit & render")
    rows = []
    for sc, sh in T.all_shots(e):
        rows.append({"shot": sh["id"], "scene": sc["id"], "seconds": sh["seconds"], "transition": sh.get("transition", "cut"),
                     "clip": "✅" if T.asset(ep, "clip", sh["id"]).exists() else ("🖼 still" if T.asset(ep, "keyframe", sh["id"]).exists() else "—")})
    df = st.data_editor(pd.DataFrame(rows), disabled=["shot", "scene", "clip"], width='stretch',
                        column_config={"seconds": st.column_config.NumberColumn("Seconds", min_value=1, max_value=10),
                                       "transition": st.column_config.SelectboxColumn("Transition", options=T.TRANSITIONS)})
    if st.button("Apply timing changes"):
        m = {r["shot"]: r for r in df.to_dict("records")}
        for _, sh in T.all_shots(e):
            sh["seconds"] = int(m[sh["id"]]["seconds"]); sh["transition"] = m[sh["id"]]["transition"]
        save(); st.toast("Saved")
    st.caption("Shots without a clip show their still, so you can preview the whole film before paying for animation.")
    c = st.columns(2)
    with c[0]:
        run("Render preview (360p)", 0.0, T.render, ep, preview=True, key="prev")
        p = T.ep_dir(ep) / "final/preview.mp4"
        if p.exists():
            st.video(str(p))
    with c[1]:
        run("Render final", 0.0, T.render, ep, key="final")
        f = T.ep_dir(ep) / f"final/{ep}.mp4"
        if f.exists():
            st.video(str(f))
            st.download_button("Download mp4", f.read_bytes(), file_name=f.name)

# ------------------------------------------------------------------ costs
else:
    st.header("Costs")
    rows = T.ledger_rows()
    if rows:
        df = pd.DataFrame(rows)
        df["usd"] = df["usd"].astype(float)
        st.metric("Total spent", money(df["usd"].sum()))
        st.bar_chart(df.groupby("kind")["usd"].sum())
        st.dataframe(df.iloc[::-1], width='stretch')
    else:
        st.info("No spend yet.")
