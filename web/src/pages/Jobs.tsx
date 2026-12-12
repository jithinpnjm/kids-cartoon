import { AnimatePresence, motion } from "framer-motion";
import { AlertCircle, Ban, CheckCircle2, Clock, Coins, Loader2, PauseCircle } from "lucide-react";
import { useState } from "react";
import { useJobAction, useJobs } from "@/api/hooks";
import { AgentAvatar, AGENT_LOOK } from "@/components/studio/agents";
import { Badge, type Tone } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, SectionTitle } from "@/components/ui/card";
import { ago, cn, money } from "@/lib/utils";

const ST: Record<string, { tone: Tone; icon: any; label: string }> = {
  awaiting_confirmation: { tone: "amber", icon: PauseCircle, label: "needs your OK" },
  queued: { tone: "violet", icon: Clock, label: "queued" },
  running: { tone: "sky", icon: Loader2, label: "running" },
  succeeded: { tone: "green", icon: CheckCircle2, label: "done" },
  failed: { tone: "red", icon: AlertCircle, label: "failed" },
  blocked: { tone: "amber", icon: Ban, label: "blocked" },
  cancelled: { tone: "neutral", icon: Ban, label: "cancelled" },
};
const TABS = ["active", "all", "succeeded", "failed", "blocked"] as const;

export default function Jobs() {
  const jobs = useJobs();
  const act = useJobAction();
  const [tab, setTab] = useState<(typeof TABS)[number]>("active");
  const list = (jobs.data ?? []).filter((j) =>
    tab === "all" ? true : tab === "active" ? ["awaiting_confirmation", "queued", "running"].includes(j.status) : j.status === tab);
  return (
    <div className="space-y-6">
      <SectionTitle eyebrow="Production queue" title="Jobs">
        <div className="glass flex rounded-full p-1">
          {TABS.map((t) => (
            <button key={t} onClick={() => setTab(t)} className={cn("relative rounded-full px-3.5 py-1.5 text-xs font-bold capitalize text-zinc-400", tab === t && "text-white")}>
              {tab === t && <motion.span layoutId="jobtab" className="absolute inset-0 rounded-full bg-white/10" />}
              <span className="relative">{t}</span>
            </button>
          ))}
        </div>
      </SectionTitle>
      <div className="space-y-3">
        <AnimatePresence initial={false}>
          {list.map((j) => {
            const st = ST[j.status] ?? ST.queued;
            const p = Object.entries(j.payload).map(([k, v]) => `${k}: ${typeof v === "string" ? v : JSON.stringify(v)}`).join(" · ");
            return (
              <motion.div key={j.id} layout initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}>
                <Card className="flex flex-wrap items-center gap-4 p-4">
                  <AgentAvatar id={j.agent_id} size={40} />
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-bold text-white">{AGENT_LOOK[j.agent_id]?.short ?? j.agent_id}</span>
                      <Badge tone={st.tone}><st.icon className={cn("h-3 w-3", j.status === "running" && "animate-spin")} />{st.label}</Badge>
                      {j.attempt > 1 && <Badge>attempt {j.attempt}</Badge>}
                      <span className="text-xs text-zinc-500">{ago(j.created_at as string)}</span>
                    </div>
                    <div className="mt-0.5 truncate font-mono text-[11px] text-zinc-500">{p}</div>
                    {j.error && <div className="mt-1 text-xs text-rose-300/90">{(j.error as any).reason ?? (j.error as any).message}{(j.error as any).missing?.length ? ` — needs ${(j.error as any).missing.join(", ")}` : ""}</div>}
                  </div>
                  <Badge tone="neutral"><Coins className="h-3 w-3" />{money(j.estimated_cost_usd)}</Badge>
                  {j.status === "awaiting_confirmation" && <Button size="sm" variant="brand" onClick={() => act.mutate({ id: j.id, action: "confirm" })}>Approve cost</Button>}
                  {["awaiting_confirmation", "queued", "running"].includes(j.status) && <Button size="sm" variant="ghost" onClick={() => act.mutate({ id: j.id, action: "cancel" })}>Cancel</Button>}
                </Card>
              </motion.div>
            );
          })}
        </AnimatePresence>
        {list.length === 0 && <div className="glass rounded-3xl p-10 text-center text-sm text-zinc-500">Nothing here.</div>}
        {act.error && <div className="text-sm text-rose-300">{(act.error as Error).message}</div>}
      </div>
    </div>
  );
}
