import { useMutation } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { Cpu, FileText, ShieldAlert } from "lucide-react";
import { api } from "@/api/client";
import { useAgents, useInvalidateAll, useJobs, useModels } from "@/api/hooks";
import { AgentAvatar } from "@/components/studio/agents";
import { Badge } from "@/components/ui/badge";
import { Card, SectionTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/field";
import { Tip } from "@/components/ui/tooltip";

export default function Agents() {
  const agents = useAgents();
  const models = useModels();
  const jobs = useJobs();
  const inv = useInvalidateAll();
  const setModel = useMutation({
    mutationFn: ({ id, model }: { id: string; model: string }) => api(`/agents/${id}/model`, { method: "PUT", json: { model_id: model } }),
    onSuccess: inv,
  });
  const mstat = Object.fromEntries((models.data ?? []).map((m) => [m.model_id, m]));
  return (
    <div className="space-y-6">
      <SectionTitle eyebrow="Agent control center" title="Your crew">
        <Badge tone="violet">{agents.data?.length ?? 0} specialists</Badge>
      </SectionTitle>
      <div className="grid gap-5 md:grid-cols-2 2xl:grid-cols-3">
        {(agents.data ?? []).map((a, i) => {
          const running = (jobs.data ?? []).filter((j) => j.agent_id === a.id && j.status === "running").length;
          const queued = (jobs.data ?? []).filter((j) => j.agent_id === a.id && j.status === "queued").length;
          return (
            <motion.div key={a.id} initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.04 }}>
              <Card className="flex h-full flex-col gap-4 p-5">
                <div className="flex items-start gap-3">
                  <div className="relative">
                    <AgentAvatar id={a.id} size={48} />
                    {running > 0 && <span className="absolute -right-1 -top-1 h-3.5 w-3.5 animate-ping rounded-full bg-emerald-400" />}
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="font-display text-lg font-black text-white">{a.name}</div>
                    <div className="text-xs text-zinc-400">{a.owns}</div>
                  </div>
                  {running > 0 ? <Badge tone="green" dot>working</Badge> : queued > 0 ? <Badge tone="violet">{queued} queued</Badge> : <Badge>idle</Badge>}
                </div>
                <div className="flex items-start gap-2 rounded-2xl bg-rose-500/[0.06] px-3 py-2 text-xs text-rose-200/80">
                  <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" />Never: {a.must_not}
                </div>
                <div>
                  <div className="mb-1.5 flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-widest text-zinc-500"><Cpu className="h-3 w-3" />Model · needs {a.capability}</div>
                  <Select value={a.model_id ?? undefined} onChange={(m) => setModel.mutate({ id: a.id, model: m })}
                    options={a.compatible_models.map((m) => ({
                      value: m,
                      label: <span className="flex items-center gap-2">{m}{mstat[m]?.preview && <Badge tone="amber">preview</Badge>}{mstat[m]?.status === "available" && mstat[m]?.provider !== "mock" && <Badge tone="green">verified</Badge>}{mstat[m]?.provider === "mock" && <Badge>offline test</Badge>}</span>,
                    }))} />
                  {a.model_error && <div className="mt-1 text-xs text-rose-300">{a.model_error}</div>}
                </div>
                <div className="mt-auto flex items-center justify-between border-t border-white/5 pt-3 text-[11px] text-zinc-500">
                  <Tip label={`prompt sha256 ${a.prompt_sha256}`}><span className="inline-flex items-center gap-1"><FileText className="h-3 w-3" />{a.prompt_version}</span></Tip>
                  <span className="capitalize">{a.priority} priority</span>
                </div>
              </Card>
            </motion.div>
          );
        })}
      </div>
    </div>
  );
}
