import { useMutation } from "@tanstack/react-query";
import { KeyRound, RefreshCw, Wallet } from "lucide-react";
import { api } from "@/api/client";
import { useBudget, useInvalidateAll, useModels, useStatus } from "@/api/hooks";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, SectionTitle } from "@/components/ui/card";
import { ago, money } from "@/lib/utils";

export default function Settings() {
  const st = useStatus();
  const b = useBudget();
  const models = useModels();
  const inv = useInvalidateAll();
  const discover = useMutation({ mutationFn: () => api("/models/discover", { method: "POST" }), onSuccess: inv });
  const src = st.data?.api_key_source;
  return (
    <div className="space-y-6">
      <SectionTitle eyebrow="Studio" title="Settings" />
      <div className="grid gap-5 lg:grid-cols-2">
        <Card className="p-6">
          <div className="mb-3 flex items-center gap-2 font-bold text-white"><KeyRound className="h-4 w-4 text-violet-300" />Gemini API key</div>
          <div className="flex items-center gap-2">
            {src ? <Badge tone={src === "keychain" ? "green" : "amber"} dot>found in {src}</Badge> : <Badge tone="red">not configured</Badge>}
          </div>
          <p className="mt-3 text-sm text-zinc-400">The key stays in the local runtime and is never sent to this page. Move it into the macOS Keychain with <code className="rounded bg-white/10 px-1.5">python -m storyforge key set</code>.</p>
        </Card>
        <Card className="p-6">
          <div className="mb-3 flex items-center gap-2 font-bold text-white"><Wallet className="h-4 w-4 text-amber-300" />Budget caps</div>
          {b.data && (
            <div className="grid grid-cols-3 gap-3">
              {[["Per job", b.data.caps.job_usd], ["Per episode", b.data.caps.episode_usd], ["Per month", b.data.caps.month_usd]].map(([l, v]) => (
                <div key={l as string} className="rounded-2xl bg-white/[0.04] p-3"><div className="text-xs text-zinc-500">{l}</div><div className="font-display text-xl font-black text-white">{money(v as number)}</div></div>
              ))}
            </div>
          )}
          <p className="mt-3 text-xs text-zinc-500">Set with STORYFORGE_BUDGET_JOB_USD / _EPISODE_USD / _MONTH_USD. Spent this month: {money(b.data?.month_spent_usd)}.</p>
        </Card>
      </div>
      <Card className="p-6">
        <div className="mb-4 flex items-center justify-between">
          <div className="font-bold text-white">Models</div>
          <Button size="sm" onClick={() => discover.mutate()} loading={discover.isPending}><RefreshCw className="h-3.5 w-3.5" />Check availability</Button>
        </div>
        <div className="grid gap-2 md:grid-cols-2">
          {(models.data ?? []).filter((m) => m.provider !== "mock").map((m) => (
            <div key={m.model_id} className="flex items-center gap-3 rounded-2xl bg-white/[0.03] px-4 py-3">
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2 font-mono text-sm text-white">{m.model_id}{m.preview && <Badge tone="amber">preview</Badge>}</div>
                <div className="truncate text-[11px] text-zinc-500">{m.capabilities.join(" · ")}</div>
              </div>
              <Badge tone={m.status === "available" ? "green" : m.status === "missing" ? "red" : "neutral"} dot>{m.status}</Badge>
              <span className="w-16 text-right text-[10px] text-zinc-500">{ago(m.last_verified_at)}</span>
            </div>
          ))}
        </div>
        {discover.error && <div className="mt-2 text-sm text-rose-300">{(discover.error as Error).message}</div>}
      </Card>
    </div>
  );
}
