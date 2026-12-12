import { AnimatePresence, motion } from "framer-motion";
import {
  ArrowRight, AudioLines, Bot, Brush, CheckCircle2, ChevronDown, Clapperboard, Film, Inbox, LayoutGrid, ListChecks, Loader2, PenLine,
  Settings2, Sparkles, Users, Wand2,
} from "lucide-react";
import { useEffect, useState } from "react";
import { NavLink, useLocation, useNavigate } from "react-router-dom";
import { SERIES, useArtifacts, useBudget, useJobs, useProgress, useProjects, useProposals } from "@/api/hooks";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Tip } from "@/components/ui/tooltip";
import { cn, money } from "@/lib/utils";
import { AgentAvatar } from "./agents";
import { ReviewDrawer } from "./review";

export const STEPS = [
  { key: "brief", label: "Brief", icon: Sparkles, done: (k: string[], ep: string) => k.includes(`episode.${ep}.brief`) },
  { key: "story", label: "Story & Script", icon: PenLine, done: (k: string[], ep: string) => k.includes(`episode.${ep}.script`) },
  { key: "world", label: "Characters & World", icon: Users, done: () => true },
  { key: "storyboard", label: "Storyboard", icon: LayoutGrid, done: (k: string[], ep: string) => k.some((x) => x.startsWith(`episode.${ep}.keyframes.`)) },
  { key: "animation", label: "Animation", icon: Film, done: (k: string[], ep: string) => k.some((x) => x.startsWith(`episode.${ep}.clips.`)) },
  { key: "audio", label: "Audio Studio", icon: AudioLines, done: (k: string[], ep: string) => k.some((x) => x.startsWith(`episode.${ep}.audio.`)) },
  { key: "compose", label: "Compose", icon: Clapperboard, done: (k: string[], ep: string) => k.includes(`episode.${ep}.timeline`) },
  { key: "qa", label: "Final QA & Export", icon: ListChecks, done: (k: string[], ep: string) => k.some((x) => x.startsWith(`episode.${ep}.final.`)) },
] as const;

export function useEpisode() {
  const { pathname } = useLocation();
  const slug = pathname.match(/^\/ep\/([^/]+)/)?.[1];
  const [ep, setEp] = useState(() => localStorage.getItem("storyforge.episode") ?? "");
  useEffect(() => { if (slug) { localStorage.setItem("storyforge.episode", slug); setEp(slug); } }, [slug]);
  return slug ?? ep;
}

function EpisodePicker({ ep }: { ep: string }) {
  const projects = useProjects();
  const nav = useNavigate();
  const loc = useLocation();
  const [open, setOpen] = useState(false);
  const eps = (projects.data ?? []).filter((p) => p.kind === "episode");
  const cur = eps.find((p) => p.slug === ep);
  return (
    <div className="relative">
      <button onClick={() => setOpen(!open)} className="glass flex w-full items-center gap-3 rounded-2xl px-3 py-2.5 text-left hover:bg-white/8">
        <span className="grid h-9 w-9 place-items-center rounded-xl bg-gradient-to-br from-amber-300 to-pink-400 text-lg">🎬</span>
        <span className="min-w-0 flex-1">
          <span className="block text-[10px] font-bold uppercase tracking-widest text-zinc-500">Episode</span>
          <span className="block truncate text-sm font-bold text-white">{cur?.title ?? "Choose an episode"}</span>
        </span>
        <ChevronDown className={cn("h-4 w-4 text-zinc-400 transition", open && "rotate-180")} />
      </button>
      <AnimatePresence>
        {open && (
          <motion.div initial={{ opacity: 0, y: -6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }}
            className="glass-strong absolute inset-x-0 top-full z-30 mt-2 overflow-hidden rounded-2xl p-1 shadow-2xl">
            {eps.map((p) => (
              <button key={p.slug} onClick={() => {
                setOpen(false);
                const step = loc.pathname.split("/")[3] ?? "story";
                nav(`/ep/${p.slug}/${step}`);
              }} className={cn("block w-full rounded-xl px-3 py-2 text-left text-sm hover:bg-white/8", p.slug === ep && "bg-violet-500/15 text-violet-100")}>
                <div className="font-semibold">{p.title}</div>
                <div className="font-mono text-[10px] text-zinc-500">{p.slug}</div>
              </button>
            ))}
            <button onClick={() => { setOpen(false); nav("/new"); }} className="mt-1 flex w-full items-center gap-2 rounded-xl px-3 py-2 text-sm font-semibold text-violet-200 hover:bg-violet-500/15">
              <Wand2 className="h-4 w-4" />New episode
            </button>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

function Rail({ ep }: { ep: string }) {
  const arts = useArtifacts(ep || undefined);
  const keys = Object.keys(arts.data ?? {});
  return (
    <aside className="sticky top-0 hidden h-screen w-72 shrink-0 flex-col gap-5 p-4 lg:flex">
      <NavLink to="/" className="flex items-center gap-3 px-2 pt-1">
        <span className="grid h-10 w-10 place-items-center rounded-2xl bg-brand shadow-[0_10px_30px_-10px_rgb(236_72_153/0.8)]">
          <Wand2 className="h-5 w-5 text-white" />
        </span>
        <span>
          <span className="block font-display text-lg font-black leading-none text-white">StoryForge</span>
          <span className="block text-[11px] font-semibold text-zinc-400">Sunny Pets Studio</span>
        </span>
      </NavLink>
      <EpisodePicker ep={ep} />
      <nav className="flex flex-1 flex-col gap-1 overflow-y-auto">
        <div className="px-3 pb-1 text-[10px] font-bold uppercase tracking-[0.2em] text-zinc-500">Production</div>
        {STEPS.map((s, i) => {
          const done = ep && s.done(keys, ep);
          const to = s.key === "world" ? "/world" : ep ? `/ep/${ep}/${s.key}` : "/";
          return (
            <NavLink key={s.key} to={to}
              className={({ isActive }) => cn("group relative flex items-center gap-3 rounded-2xl px-3 py-2 text-sm font-semibold text-zinc-400 transition hover:bg-white/5 hover:text-white",
                isActive && "bg-white/[0.07] text-white shadow-inner ring-1 ring-white/10")}>
              {({ isActive }) => (
                <>
                  {isActive && <motion.span layoutId="rail-active" className="absolute inset-y-2 left-0 w-1 rounded-full bg-brand" />}
                  <span className={cn("grid h-8 w-8 place-items-center rounded-xl bg-white/5 text-zinc-300 transition group-hover:bg-white/10", isActive && "bg-brand text-white")}>
                    <s.icon className="h-4 w-4" />
                  </span>
                  <span className="flex-1">{s.label}</span>
                  {done ? <CheckCircle2 className="h-4 w-4 text-emerald-400" /> : <span className="text-[10px] font-bold text-zinc-600">{i + 1}</span>}
                </>
              )}
            </NavLink>
          );
        })}
        <div className="mt-4 px-3 pb-1 text-[10px] font-bold uppercase tracking-[0.2em] text-zinc-500">Studio</div>
        {[{ to: "/agents", label: "Agents", icon: Bot }, { to: "/jobs", label: "Jobs", icon: Loader2 }, { to: "/settings", label: "Settings", icon: Settings2 }].map((x) => (
          <NavLink key={x.to} to={x.to} className={({ isActive }) => cn("flex items-center gap-3 rounded-2xl px-3 py-1.5 text-sm font-semibold text-zinc-400 hover:bg-white/5 hover:text-white", isActive && "bg-white/[0.07] text-white")}>
            <span className="grid h-8 w-8 place-items-center rounded-xl bg-white/5"><x.icon className="h-4 w-4" /></span>{x.label}
          </NavLink>
        ))}
      </nav>
      <div className="glass hidden rounded-3xl p-4 [@media(min-height:1000px)]:block">
        <div className="flex items-center gap-2 text-xs font-bold text-zinc-300"><Brush className="h-3.5 w-3.5 text-pink-300" />Original characters only</div>
        <p className="mt-1 text-[11px] leading-relaxed text-zinc-500">Ages 2–6 · gentle, safe, kind. Every paid step shows its cost and waits for you.</p>
      </div>
    </aside>
  );
}

function BudgetMeter() {
  const b = useBudget();
  if (!b.data) return null;
  const used = b.data.month_spent_usd + b.data.month_reserved_usd;
  const pct = Math.min(100, (used / b.data.caps.month_usd) * 100);
  return (
    <Tip label={`Spent ${money(b.data.month_spent_usd)} + queued ${money(b.data.month_reserved_usd)} of ${money(b.data.caps.month_usd)} this month`}>
      <div className="glass hidden items-center gap-3 rounded-full py-1.5 pl-3 pr-4 md:flex">
        <span className="text-[11px] font-bold text-zinc-400">This month</span>
        <div className="h-2 w-28 overflow-hidden rounded-full bg-white/10">
          <motion.div className="h-full rounded-full bg-brand" initial={{ width: 0 }} animate={{ width: `${pct}%` }} />
        </div>
        <span className="text-xs font-bold text-white">{money(b.data.month_spent_usd)}</span>
        <span className="text-[11px] text-zinc-500">/ {money(b.data.caps.month_usd)}</span>
      </div>
    </Tip>
  );
}

function JobPill() {
  const jobs = useJobs();
  const nav = useNavigate();
  const live = (jobs.data ?? []).filter((j) => ["queued", "running", "awaiting_confirmation"].includes(j.status));
  const running = live.filter((j) => j.status === "running");
  return (
    <button onClick={() => nav("/jobs")} className="glass flex items-center gap-2 rounded-full py-1.5 pl-1.5 pr-3.5 hover:bg-white/8">
      <span className="flex -space-x-2">
        {running.slice(0, 3).map((j) => <AgentAvatar key={j.id} id={j.agent_id} size={26} className="ring-2 ring-ink-900" />)}
        {running.length === 0 && <span className="grid h-[26px] w-[26px] place-items-center rounded-full bg-white/8"><Bot className="h-3.5 w-3.5 text-zinc-400" /></span>}
      </span>
      <span className="text-xs font-bold text-white">{running.length ? `${running.length} working` : "Agents idle"}</span>
      {live.length - running.length > 0 && <Badge tone="violet">{live.length - running.length} waiting</Badge>}
      {running.length > 0 && <Loader2 className="h-3.5 w-3.5 animate-spin text-violet-300" />}
    </button>
  );
}

/** Where the step lives in the UI for each production step id. */
const STEP_PAGE: Record<string, string> = {
  brief: "brief", script: "story", storyboard: "storyboard", keyframes: "storyboard", clips: "animation",
  voices: "audio", timeline: "compose", final: "qa", final_qa: "qa",
};

function NextStep({ ep }: { ep: string }) {
  const pr = useProgress(ep);
  const loc = useLocation();
  const nav = useNavigate();
  const steps = pr.data?.steps ?? [];
  if (!steps.length) return null;
  const next = pr.data?.next;
  const page = next ? STEP_PAGE[next.id] : "qa";
  const here = loc.pathname.endsWith(`/${page}`);
  return (
    <div className="mb-5 flex flex-wrap items-center gap-3 rounded-3xl bg-gradient-to-r from-violet-500/12 via-fuchsia-500/8 to-transparent px-4 py-3 ring-1 ring-violet-400/20">
      <div className="flex flex-wrap items-center gap-1.5">
        {steps.map((s, i) => (
          <span key={s.id} className="flex items-center gap-1.5">
            <span className={cn("rounded-full px-2.5 py-1 text-[11px] font-bold",
              s.done ? "bg-emerald-400/15 text-emerald-200" : next?.id === s.id ? "bg-violet-500/80 text-white shadow-lg shadow-violet-500/30" : "bg-white/5 text-zinc-500")}>
              {s.done && <CheckCircle2 className="mr-1 inline h-3 w-3" />}{s.label}
            </span>
            {i < steps.length - 1 && <span className="h-px w-2 bg-white/10" />}
          </span>
        ))}
      </div>
      <div className="ml-auto flex items-center gap-2 text-sm">
        {next ? (
          <>
            <span className="text-zinc-300">Next step: <b className="text-white">{next.label}</b></span>
            {!here && <Button size="sm" variant="brand" onClick={() => nav(`/ep/${ep}/${page}`)}>Go<ArrowRight className="h-3.5 w-3.5" /></Button>}
          </>
        ) : <span className="font-bold text-emerald-200">All steps approved — ready to publish</span>}
      </div>
    </div>
  );
}

export function Shell({ children }: { children: React.ReactNode }) {
  const ep = useEpisode();
  const projects = useProjects();
  const props = useProposals("open");
  const [review, setReview] = useState(false);
  const loc = useLocation();
  const title = projects.data?.find((p) => p.slug === ep)?.title;
  const n = props.data?.length ?? 0;
  const step = STEPS.find((s) => loc.pathname.endsWith(`/${s.key}`) || (s.key === "world" && loc.pathname === "/world"));
  return (
    <div className="flex min-h-screen">
      <Rail ep={ep} />
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex items-center gap-3 px-6 py-4 backdrop-blur-xl [background:linear-gradient(180deg,rgb(7_6_13/0.85),rgb(7_6_13/0.4))]">
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-2 text-xs font-semibold text-zinc-500">
              <span>{SERIES === "sunny-pets" ? "Sunny Pets" : SERIES}</span>
              {title && <><span>/</span><span className="truncate text-zinc-300">{title}</span></>}
              {step && <><span>/</span><span className="text-violet-300">{step.label}</span></>}
            </div>
          </div>
          <BudgetMeter />
          <JobPill />
          <Button variant={n ? "brand" : "glass"} size="md" onClick={() => setReview(true)}>
            <Inbox className="h-4 w-4" />Review{n > 0 && <span className="rounded-full bg-white/25 px-1.5 text-[11px]">{n}</span>}
          </Button>
        </header>
        <main className="mx-auto w-full max-w-[1400px] flex-1 px-6 pb-16 pt-2">
          {ep && <NextStep ep={ep} />}
          <AnimatePresence mode="wait">
            <motion.div key={loc.pathname} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }} transition={{ duration: 0.22 }}>
              {children}
            </motion.div>
          </AnimatePresence>
        </main>
      </div>
      <ReviewDrawer open={review} onOpenChange={setReview} />
    </div>
  );
}
