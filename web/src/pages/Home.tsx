import { motion } from "framer-motion";
import { ArrowRight, Clapperboard, Inbox, Sparkles, Wand2 } from "lucide-react";
import { Link } from "react-router-dom";
import { useArtifacts, useProjects, useProposals, useStatus, type Project } from "@/api/hooks";
import { STEPS } from "@/components/studio/shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useBible } from "@/lib/cast";

function EpisodeCard({ p, i }: { p: Project; i: number }) {
  const a = useArtifacts(p.slug);
  const keys = Object.keys(a.data ?? {});
  const cover = Object.entries(a.data ?? {}).find(([k, v]) => k.includes(".keyframes.") && v.current?.url)?.[1]?.current?.url;
  const done = STEPS.filter((s) => s.done(keys, p.slug)).length;
  const stale = Object.values(a.data ?? {}).filter((x) => x.stale).length;
  return (
    <motion.div initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.06 }}>
      <Link to={`/ep/${p.slug}/storyboard`} className="group glass block overflow-hidden rounded-4xl transition hover:-translate-y-1 hover:shadow-[0_30px_80px_-40px_rgb(236_72_153/0.6)]">
        <div className="checker relative aspect-video overflow-hidden">
          {cover && <img src={cover} className="h-full w-full object-cover transition duration-700 group-hover:scale-105" />}
          <div className="absolute inset-0 bg-gradient-to-t from-ink-950 via-ink-950/20 to-transparent" />
          <div className="absolute left-4 top-4 flex gap-1.5">
            {stale > 0 && <Badge tone="amber">{stale} to refresh</Badge>}
          </div>
          <div className="absolute inset-x-5 bottom-4">
            <div className="font-display text-xl font-black text-white drop-shadow">{p.title}</div>
            <div className="font-mono text-[11px] text-zinc-400">{p.slug}</div>
          </div>
        </div>
        <div className="flex items-center gap-3 px-5 py-4">
          <div className="flex flex-1 gap-1">
            {STEPS.map((s) => <span key={s.key} className={`h-1.5 flex-1 rounded-full ${s.done(keys, p.slug) ? "bg-brand" : "bg-white/10"}`} />)}
          </div>
          <span className="text-xs font-bold text-zinc-400">{done}/{STEPS.length}</span>
          <ArrowRight className="h-4 w-4 text-zinc-500 transition group-hover:translate-x-1 group-hover:text-white" />
        </div>
      </Link>
    </motion.div>
  );
}

export default function Home() {
  const projects = useProjects();
  const bible = useBible();
  const props = useProposals("open");
  const st = useStatus();
  const eps = (projects.data ?? []).filter((p) => p.kind === "episode");
  return (
    <div className="space-y-8">
      <Card className="overflow-hidden rounded-4xl p-0">
        <div className="relative grid gap-6 p-8 md:grid-cols-[1.2fr_1fr] md:p-10">
          <div className="pointer-events-none absolute -left-20 -top-24 h-72 w-72 rounded-full bg-violet-600/30 blur-3xl" />
          <div className="pointer-events-none absolute -bottom-24 right-10 h-72 w-72 rounded-full bg-pink-500/25 blur-3xl" />
          <div className="relative">
            <Badge tone="violet" dot>Sunny Pets · ages 2–6</Badge>
            <h1 className="mt-4 font-display text-4xl font-black leading-tight tracking-tight text-white md:text-5xl">
              Make the next <span className="text-gradient">gentle little adventure</span>
            </h1>
            <p className="mt-3 max-w-lg text-zinc-400">Twelve specialist agents draft, draw, animate and voice — you direct and approve every step. Nothing is spent without showing you the cost first.</p>
            <div className="mt-6 flex flex-wrap gap-3">
              <Link to="/new"><Button variant="brand" size="lg"><Wand2 className="h-5 w-5" />Start a new episode</Button></Link>
              <Link to="/world"><Button size="lg"><Sparkles className="h-5 w-5" />Meet the cast</Button></Link>
            </div>
            <div className="mt-6 flex flex-wrap gap-3 text-xs text-zinc-400">
              <span className="glass rounded-full px-3 py-1"><b className="text-white">{st.data?.artifacts ?? "–"}</b> assets tracked</span>
              <span className="glass rounded-full px-3 py-1"><b className="text-white">{eps.length}</b> episodes</span>
              <span className="glass rounded-full px-3 py-1 inline-flex items-center gap-1"><Inbox className="h-3 w-3" /><b className="text-white">{props.data?.length ?? 0}</b> to review</span>
            </div>
          </div>
          <div className="relative flex items-end justify-center gap-[-1rem]">
            {bible.chars.slice(0, 5).map((c, i) => (
              <motion.div key={c.id} initial={{ opacity: 0, y: 30, rotate: -6 + i * 3 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.1 + i * 0.08, type: "spring" }}
                className="-mx-3 w-28 overflow-hidden rounded-3xl bg-white shadow-2xl ring-4" style={{ ["--tw-ring-color" as any]: c.color, transform: `translateY(${[10, -6, -16, -6, 10][i]}px)` }}>
                {c.sheet ? <img src={c.sheet} className="aspect-[3/4] w-full object-cover object-left" /> : <div className="aspect-[3/4]" />}
                <div className="py-1.5 text-center text-xs font-black text-ink-950" style={{ background: c.color }}>{c.name}</div>
              </motion.div>
            ))}
          </div>
        </div>
      </Card>

      <div>
        <div className="mb-4 flex items-end justify-between">
          <h2 className="font-display text-2xl font-black text-white">Episodes</h2>
          <Link to="/new" className="text-sm font-semibold text-violet-300 hover:text-violet-200">+ New episode</Link>
        </div>
        <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-3">
          {eps.map((p, i) => <EpisodeCard key={p.slug} p={p} i={i} />)}
          <Link to="/new" className="grid min-h-60 place-items-center rounded-4xl border-2 border-dashed border-white/10 text-zinc-500 transition hover:border-violet-400/50 hover:text-violet-200">
            <div className="text-center"><Clapperboard className="mx-auto mb-2 h-8 w-8" /><div className="font-bold">New episode</div></div>
          </Link>
        </div>
      </div>
    </div>
  );
}
