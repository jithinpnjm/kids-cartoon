import { AnimatePresence, motion } from "framer-motion";
import { ArrowRight, Check, GitCompareArrows, Inbox, X } from "lucide-react";
import { useState } from "react";
import { api, type ProposalOut } from "@/api/client";
import { useDecide, useProposals } from "@/api/hooks";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Drawer } from "@/components/ui/dialog";
import { Textarea } from "@/components/ui/field";
import { ago, money } from "@/lib/utils";
import { AgentAvatar, AGENT_LOOK } from "./agents";
import { Empty, Waveform } from "./media";
import { useQuery } from "@tanstack/react-query";

function Preview({ url, mime, content }: { url?: string | null; mime?: string | null; content?: unknown }) {
  if (url && mime?.startsWith("image/")) return <img src={url} className="w-full rounded-2xl object-cover" />;
  if (url && mime?.startsWith("video/")) return <video src={url} controls className="w-full rounded-2xl" />;
  if (url && mime?.startsWith("audio/")) return <Waveform src={url} />;
  if (content != null)
    return <pre className="max-h-72 overflow-auto rounded-2xl bg-black/30 p-4 text-[11px] leading-relaxed text-zinc-300 ring-1 ring-white/5">{JSON.stringify(content, null, 2)}</pre>;
  return <div className="text-xs text-zinc-500">no preview</div>;
}

function Compare({ v }: { v: any }) {
  const cur = useQuery({ queryKey: ["artifact", v.logical_key], queryFn: () => api<any>(`/artifacts/${v.logical_key}`) });
  const before = cur.data?.current;
  const isNew = !before || before.id === v.id;
  return (
    <div className="grid gap-3 md:grid-cols-2">
      <div>
        <div className="mb-1.5 text-[11px] font-bold uppercase tracking-wider text-zinc-500">{isNew ? "Current" : `Now · v${before.version}`}</div>
        {isNew ? <div className="grid h-full min-h-24 place-items-center rounded-2xl border border-dashed border-white/10 text-xs text-zinc-500">nothing yet — this is new</div>
          : <Preview url={before.url} mime={before.mime} content={before.content} />}
      </div>
      <div>
        <div className="mb-1.5 text-[11px] font-bold uppercase tracking-wider text-violet-300">Proposed · v{v.version}</div>
        <Preview url={v.url} mime={v.mime} content={v.content} />
      </div>
    </div>
  );
}

function ProposalCard({ p }: { p: ProposalOut }) {
  const [comment, setComment] = useState("");
  const [compare, setCompare] = useState(true);
  const decide = useDecide();
  const r: any = p.result;
  const changed: string[] = r?.change_summary?.changed_fields ?? [];
  const stale: string[] = (p.impact as any)?.stale_nodes ?? [];
  const invalid = p.status === "invalid";
  return (
    <motion.div layout initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, x: 40 }}
      className="glass rounded-3xl p-5">
      <div className="flex items-start gap-3">
        <AgentAvatar id={p.agent_id ?? ""} size={40} />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-bold text-white">{AGENT_LOOK[p.agent_id ?? ""]?.short ?? p.agent_id}</span>
            {invalid ? <Badge tone="red">failed validation</Badge> : <Badge tone="violet" dot>awaiting approval</Badge>}
            <span className="text-xs text-zinc-500">{ago(p.created_at as string)}</span>
            {r?.usage?.cost_usd != null && <Badge tone="neutral">{money(r.usage.cost_usd)}</Badge>}
          </div>
          <div className="mt-1 text-sm text-zinc-300">{p.summary}</div>
        </div>
      </div>

      {changed.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-1.5">
          {changed.slice(0, 8).map((c) => <Badge key={c} tone="sky">{c}</Badge>)}
          {changed.length > 8 && <Badge>+{changed.length - 8} more</Badge>}
        </div>
      )}
      {(r?.checks ?? []).map((c: any, i: number) => (
        <div key={i} className="mt-3 flex flex-wrap items-center gap-2 text-xs">
          {c.check_failed ? <Badge tone="amber">check failed — review manually</Badge>
            : c.findings?.length ? <Badge tone="amber">{c.findings.length} issue(s) found</Badge>
            : <Badge tone="green" dot>passed the check</Badge>}
          <span className="text-zinc-500">{c.target} · checked by {c.checked_by ?? "validator"}{c.escalated ? " (escalated to the strong validator)" : ""}</span>
        </div>
      ))}
      {(r?.warnings ?? []).map((w: string) => <div key={w} className="mt-2 rounded-xl bg-amber-500/10 px-3 py-2 text-xs text-amber-200">{w}</div>)}
      {invalid && <div className="mt-2 rounded-xl bg-rose-500/10 px-3 py-2 text-xs text-rose-200">{JSON.stringify((p.impact as any).invalid)}</div>}

      <div className="mt-4 space-y-4">
        {p.versions.map((v: any) => (
          <div key={v.id}>
            <div className="mb-2 flex items-center justify-between text-xs">
              <span className="font-mono text-zinc-400">{v.logical_key}</span>
              <button onClick={() => setCompare(!compare)} className="inline-flex items-center gap-1 text-violet-300 hover:text-violet-200">
                <GitCompareArrows className="h-3.5 w-3.5" />{compare ? "proposed only" : "compare"}
              </button>
            </div>
            {compare ? <Compare v={v} /> : <Preview url={v.url} mime={v.mime} content={v.content} />}
            {v.inputs?.length > 0 && (
              <div className="mt-2 flex flex-wrap items-center gap-1 text-[11px] text-zinc-500">
                built from {v.inputs.map((i: any) => <span key={i.logical_key} className="rounded-md bg-white/5 px-1.5 py-0.5 font-mono">{i.logical_key} v{i.version}</span>)}
              </div>
            )}
          </div>
        ))}
      </div>

      {stale.length > 0 && (
        <div className="mt-4 rounded-2xl bg-amber-500/8 p-3 ring-1 ring-amber-400/20">
          <div className="mb-1.5 flex items-center gap-1.5 text-xs font-bold text-amber-200"><ArrowRight className="h-3.5 w-3.5" />Approving marks {stale.length} item(s) for regeneration</div>
          <div className="flex flex-wrap gap-1">{stale.map((s) => <span key={s} className="rounded-md bg-black/20 px-1.5 py-0.5 font-mono text-[11px] text-amber-100/80">{s}</span>)}</div>
        </div>
      )}

      <div className="mt-4 flex flex-col gap-2 sm:flex-row sm:items-end">
        <Textarea value={comment} onChange={(e) => setComment(e.target.value)} placeholder="Note for the history (optional)" className="min-h-10 flex-1 py-2" />
        <div className="flex gap-2">
          <Button variant="danger" onClick={() => decide.mutate({ p, approve: false, comment })} loading={decide.isPending}><X className="h-4 w-4" />Reject</Button>
          <Button variant="success" disabled={invalid} onClick={() => decide.mutate({ p, approve: true, comment })} loading={decide.isPending}><Check className="h-4 w-4" />Approve</Button>
        </div>
      </div>
      {decide.error && <div className="mt-2 text-xs text-rose-300">{(decide.error as Error).message}</div>}
    </motion.div>
  );
}

export function ReviewDrawer({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const open_ = useProposals("open");
  const invalid = useProposals("invalid");
  const all = [...(open_.data ?? []), ...(invalid.data ?? [])];
  return (
    <Drawer open={open} onOpenChange={onOpenChange} width="max-w-3xl" title="Review inbox"
      subtitle="Agents only propose. Nothing becomes part of the episode until you approve this exact version.">
      {all.length === 0 ? (
        <Empty icon={<Inbox className="h-6 w-6" />} title="All caught up">New proposals from the agents will appear here for you to compare, approve or reject.</Empty>
      ) : (
        <div className="space-y-4"><AnimatePresence>{all.map((p) => <ProposalCard key={p.id} p={p} />)}</AnimatePresence></div>
      )}
    </Drawer>
  );
}
