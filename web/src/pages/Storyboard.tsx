import { motion } from "framer-motion";
import { Clapperboard, LayoutGrid, Wand2 } from "lucide-react";
import { useState } from "react";
import { linesOf, shotsOf, useArtifacts, useSubmit, type Scene, type Script, type Shot } from "@/api/hooks";
import { CostButton } from "@/components/studio/cost-button";
import { Empty, StaleBadge, Thumb } from "@/components/studio/media";
import { ShotDrawer } from "@/components/studio/shot-drawer";
import { useEpisode } from "@/components/studio/shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { SectionTitle } from "@/components/ui/card";
import { charColor } from "@/lib/utils";

export default function Storyboard() {
  const ep = useEpisode();
  const a = useArtifacts(ep);
  const submit = useSubmit();
  const [sel, setSel] = useState<{ scene?: Scene; shot: Shot } | null>(null);
  const s = a.data?.[`episode.${ep}.script`]?.current?.content as Script | undefined;
  const board = a.data?.[`episode.${ep}.storyboard`];
  const shots = shotsOf(s);
  const missing = shots.filter(({ shot }) => !a.data?.[`episode.${ep}.keyframes.${shot.id}.png`]?.current || a.data?.[`episode.${ep}.keyframes.${shot.id}.png`]?.stale);
  if (!s) return <Empty icon={<LayoutGrid className="h-6 w-6" />} title="No script yet">Write and approve the script first.</Empty>;
  return (
    <div className="space-y-6">
      <SectionTitle eyebrow="Step 4 · Storyboard Director + Visual Artist" title="Storyboard">
        <StaleBadge a={board} />
        {s.scenes?.length ? <CostButton agent="storyboard_director" variant="glass" payload={{ episode: ep }} label={board ? "Re-plan shots" : "Plan the shots"} icon={<Clapperboard className="h-4 w-4" />} /> : null}
        {board?.current && missing.length > 0 && (
          <Button variant="brand" loading={submit.isPending} onClick={() => missing.forEach(({ shot }) => submit.mutate({ agent_id: "visual_artist", payload: { episode: ep, shot: shot.id } }))}>
            <Wand2 className="h-4 w-4" />Draw {missing.length} missing frame{missing.length > 1 ? "s" : ""}
          </Button>
        )}
      </SectionTitle>
      <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4">
        {shots.map(({ scene, shot }, i) => {
          const kf = a.data?.[`episode.${ep}.keyframes.${shot.id}.png`];
          const clip = a.data?.[`episode.${ep}.clips.${shot.id}.mp4`];
          return (
            <motion.button key={shot.id} initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.035 }}
              whileHover={{ y: -4 }} onClick={() => setSel({ scene, shot })} className="group text-left">
              <Thumb image={kf?.current?.url} video={clip?.current?.url} alt={shot.id} className="ring-1 ring-white/10 transition group-hover:ring-violet-400/60">
                <div className="absolute left-2 top-2 flex gap-1">
                  <span className="rounded-lg bg-black/60 px-2 py-0.5 font-mono text-[11px] font-bold text-white backdrop-blur">{i + 1}</span>
                  <StaleBadge a={kf} />
                </div>
                <div className="absolute bottom-2 left-2 flex gap-1">
                  {(shot.characters ?? []).map((c) => <span key={c} className="h-5 w-5 rounded-full ring-2 ring-black/50" style={{ background: charColor(c) }} title={c} />)}
                </div>
              </Thumb>
              <div className="mt-2.5 px-1">
                <div className="flex items-center gap-1.5">
                  <span className="font-mono text-[11px] font-bold text-violet-300">{shot.id}</span>
                  {shot.camera && <Badge>{shot.camera}</Badge>}
                  <span className="ml-auto text-[11px] text-zinc-500">{shot.seconds ?? 5}s</span>
                </div>
                <p className="mt-1 line-clamp-2 text-sm text-zinc-300">{shot.action ?? shot.keyframe}</p>
                {linesOf(shot)[0] && <p className="mt-1 line-clamp-1 text-xs italic text-zinc-500">“{linesOf(shot)[0].text}”</p>}
              </div>
            </motion.button>
          );
        })}
      </div>
      <ShotDrawer ep={ep} scene={sel?.scene} shot={sel?.shot} open={!!sel} onOpenChange={(o) => !o && setSel(null)} />
    </div>
  );
}
