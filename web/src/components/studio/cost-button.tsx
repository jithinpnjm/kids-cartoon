import { Coins, Sparkles } from "lucide-react";
import { useMemo } from "react";
import { useEstimate, useJobs, useSubmit } from "@/api/hooks";
import { Button } from "@/components/ui/button";
import { Tip } from "@/components/ui/tooltip";
import { money } from "@/lib/utils";

const same = (a: Record<string, unknown>, b: Record<string, unknown>) =>
  Object.entries(a).every(([k, v]) => JSON.stringify(b?.[k]) === JSON.stringify(v));

/** Every generate button shows its estimated cost first; clicking it is the confirmation. */
export function CostButton({ agent, payload, label, icon, variant = "brand", size = "md", rerun, disabled, className }: {
  agent: string; payload: Record<string, unknown>; label: string; icon?: React.ReactNode;
  variant?: "brand" | "glass" | "soft"; size?: "sm" | "md" | "lg"; rerun?: boolean; disabled?: boolean; className?: string;
}) {
  const est = useEstimate(agent, payload, !disabled);
  const jobs = useJobs();
  const submit = useSubmit();
  const active = useMemo(() => (jobs.data ?? []).find((j) => j.agent_id === agent && ["queued", "running"].includes(j.status) && same(payload, j.payload)), [jobs.data, agent, payload]);
  const err = est.error as Error | null;
  const cost = est.data?.estimated_cost_usd;
  const gated = !!err && /^Next step:/.test(err.message);
  return (
    <span className="inline-flex flex-col items-end gap-1">
    <Tip label={err ? `Can't run yet: ${err.message}` : est.data ? `${est.data.model_id} · ${cost ? `about ${money(cost)}` : "no cost"} · click to queue` : "estimating…"}>
      <span className="inline-flex">
        <Button variant={variant} size={size} className={className} disabled={disabled || !!err} loading={submit.isPending || !!active}
          onClick={() => submit.mutate({ agent_id: agent, payload, rerun: rerun ?? true })}>
          {!submit.isPending && !active && (icon ?? <Sparkles className="h-4 w-4" />)}
          {active ? (active.status === "running" ? "Generating…" : "Queued…") : label}
          {!active && est.data && (
            <span className="ml-1 inline-flex items-center gap-1 rounded-full bg-black/25 px-2 py-0.5 text-[10px] font-bold">
              <Coins className="h-3 w-3" />{money(cost)}
            </span>
          )}
        </Button>
      </span>
    </Tip>
    {gated && <span className="max-w-64 text-right text-[11px] font-semibold text-amber-200/90">{err!.message.replace(/ - approve it before this step$/, " first")}</span>}
    </span>
  );
}
