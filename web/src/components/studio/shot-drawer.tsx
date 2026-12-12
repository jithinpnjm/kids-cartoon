import { useQuery } from "@tanstack/react-query";
import { Camera, Clock, Film, ImageIcon, Mic2, Move, Send } from "lucide-react";
import { useState } from "react";
import { api } from "@/api/client";
import { linesOf, useArtifacts, useSubmit, type Scene, type Shot } from "@/api/hooks";
import { Badge, CharChip } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Drawer } from "@/components/ui/dialog";
import { Textarea } from "@/components/ui/field";
import { useBible } from "@/lib/cast";
import { ago, charColor, cn, money } from "@/lib/utils";
import { CostButton } from "./cost-button";
import { StaleBadge, Waveform } from "./media";

function Versions({ k, kind }: { k: string; kind: "image" | "video" }) {
  const q = useQuery({ queryKey: ["artifact", k], queryFn: () => api<any>(`/artifacts/${k}`), refetchInterval: 4000, retry: false });
  const [sel, setSel] = useState<string | null>(null);
  const vs: any[] = q.data?.versions ?? [];
  const cur = vs.find((v) => v.id === (sel ?? q.data?.current?.id)) ?? vs[vs.length - 1];
  if (!cur) return <div className="checker grid aspect-video place-items-center rounded-3xl text-sm text-zinc-500">not made yet</div>;
  return (
    <div className="space-y-3">
      <div className="relative overflow-hidden rounded-3xl">
        {kind === "image" ? <img src={cur.url} className="aspect-video w-full object-cover" /> : <video key={cur.url} src={cur.url} controls className="aspect-video w-full bg-black" />}
        <div className="absolute left-3 top-3 flex gap-1.5">
          <Badge className="bg-ink-950/80" tone={cur.status === "committed" ? "green" : cur.status === "proposed" ? "violet" : "neutral"}>v{cur.version} · {cur.status}</Badge>
          <StaleBadge a={q.data} />
        </div>
      </div>
      {vs.length > 1 && (
        <div className="flex gap-2 overflow-x-auto pb-1">
          {vs.map((v) => (
            <button key={v.id} onClick={() => setSel(v.id)} className={cn("relative w-28 shrink-0 overflow-hidden rounded-xl ring-2 transition", v.id === cur.id ? "ring-violet-400" : "ring-transparent opacity-70 hover:opacity-100")}>
              {kind === "image" ? <img src={v.url} className="aspect-video w-full object-cover" /> : <div className="grid aspect-video place-items-center bg-black/40"><Film className="h-4 w-4" /></div>}
              <span className="absolute bottom-1 left-1 rounded-md bg-black/60 px-1 text-[10px] font-bold">v{v.version}</span>
              {v.status === "rejected" && <span className="absolute inset-0 bg-rose-950/50" />}
            </button>
          ))}
        </div>
      )}
      <div className="text-[11px] text-zinc-500">{cur.agent_id ?? "imported"} · {cur.model_id ?? "—"} · {money(cur.cost_usd)} · {ago(cur.created_at)}</div>
    </div>
  );
}

export function ShotDrawer({ ep, scene, shot, open, onOpenChange }: { ep: string; scene?: Scene; shot?: Shot; open: boolean; onOpenChange: (o: boolean) => void }) {
  const a = useArtifacts(ep);
  const bible = useBible();
  const submit = useSubmit();
  const [ask, setAsk] = useState("");
  if (!shot) return null;
  const hasBoard = !!a.data?.[`episode.${ep}.storyboard`]?.current;
  const lines = linesOf(shot);
  return (
    <Drawer open={open} onOpenChange={onOpenChange} width="max-w-4xl"
      title={<span className="flex items-center gap-2"><span className="font-mono text-violet-300">{shot.id}</span>{scene?.location && <span className="text-sm font-semibold capitalize text-zinc-400">· {scene.location}</span>}</span>}
      subtitle={shot.action ?? shot.keyframe}>
      <div className="space-y-7">
        <div className="flex flex-wrap gap-2">
          {shot.camera && <Badge><Camera className="h-3 w-3" />{shot.camera}</Badge>}
          {shot.move && <Badge><Move className="h-3 w-3" />{shot.move}</Badge>}
          <Badge><Clock className="h-3 w-3" />{shot.seconds ?? 5}s</Badge>
          {(shot.characters ?? []).map((c) => <CharChip key={c} id={c} name={bible.byId[c]?.name} color={charColor(c)} />)}
        </div>

        <div className="grid gap-6 lg:grid-cols-2">
          <section>
            <div className="mb-3 flex items-center justify-between">
              <div className="flex items-center gap-2 font-bold text-white"><ImageIcon className="h-4 w-4 text-pink-300" />Keyframe</div>
              <CostButton agent="visual_artist" size="sm" variant="soft" disabled={!hasBoard} payload={{ episode: ep, shot: shot.id }} label="Generate" />
            </div>
            <Versions k={`episode.${ep}.keyframes.${shot.id}.png`} kind="image" />
            {!hasBoard && <p className="mt-2 text-xs text-amber-200/80">Plan the storyboard first — the Visual Artist draws from it.</p>}
          </section>
          <section>
            <div className="mb-3 flex items-center justify-between">
              <div className="flex items-center gap-2 font-bold text-white"><Film className="h-4 w-4 text-sky-300" />Animated clip</div>
              <CostButton agent="animation_director" size="sm" variant="soft" payload={{ episode: ep, shot: shot.id }} label="Animate" />
            </div>
            <Versions k={`episode.${ep}.clips.${shot.id}.mp4`} kind="video" />
          </section>
        </div>

        {lines.length > 0 && (
          <section>
            <div className="mb-3 flex items-center gap-2 font-bold text-white"><Mic2 className="h-4 w-4 text-teal-300" />Voices</div>
            <div className="space-y-3">
              {lines.map((d, i) => {
                const k = `episode.${ep}.audio.${shot.id}_${i}_${d.who}.wav`;
                const art = a.data?.[k];
                return (
                  <div key={i} className="glass rounded-2xl p-3">
                    <div className="mb-2 flex items-center gap-2 text-sm">
                      <CharChip id={d.who} name={bible.byId[d.who]?.name} color={charColor(d.who)} />
                      <span className="flex-1 text-zinc-200">“{d.text}”</span>
                      <StaleBadge a={art} />
                      <CostButton agent="voice_director" size="sm" variant="glass" payload={{ episode: ep, shot: shot.id, line: i }} label={art ? "Re-record" : "Record"} />
                    </div>
                    <Waveform src={art?.current?.url} color={charColor(d.who)} />
                  </div>
                );
              })}
            </div>
          </section>
        )}

        <section className="glass rounded-3xl p-4">
          <div className="mb-2 text-sm font-bold text-white">Change this shot</div>
          <Textarea value={ask} onChange={(e) => setAsk(e.target.value)} placeholder="Make it a low angle and have Bobo wave at the camera." className="min-h-20" />
          <div className="mt-2 flex items-center justify-between gap-3">
            <p className="text-xs text-zinc-500">Goes to the Story Architect as a scoped revision of {shot.id}. Images and clips built from it get flagged to refresh.</p>
            <Button variant="brand" size="sm" disabled={ask.length < 5} loading={submit.isPending}
              onClick={() => submit.mutate({ agent_id: "story_architect", payload: { episode: ep, instruction: `In ${shot.id}: ${ask}` } }, { onSuccess: () => setAsk("") })}>
              <Send className="h-3.5 w-3.5" />Send
            </Button>
          </div>
        </section>
      </div>
    </Drawer>
  );
}
