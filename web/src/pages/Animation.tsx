import { ArrowRight, Film } from "lucide-react";
import { shotsOf, useArtifacts, type Script } from "@/api/hooks";
import { CostButton } from "@/components/studio/cost-button";
import { Empty, StaleBadge, Thumb } from "@/components/studio/media";
import { useEpisode } from "@/components/studio/shell";
import { Badge } from "@/components/ui/badge";
import { Card, SectionTitle } from "@/components/ui/card";

export default function Animation() {
  const ep = useEpisode();
  const a = useArtifacts(ep);
  const s = a.data?.[`episode.${ep}.script`]?.current?.content as Script | undefined;
  const shots = shotsOf(s);
  if (!s) return <Empty icon={<Film className="h-6 w-6" />} title="No script yet">Write and approve the script first.</Empty>;
  const done = shots.filter(({ shot }) => a.data?.[`episode.${ep}.clips.${shot.id}.mp4`]?.current).length;
  return (
    <div className="space-y-6">
      <SectionTitle eyebrow="Step 5 · Animation Director" title="Animation">
        <Badge tone="sky">{done}/{shots.length} clips</Badge>
      </SectionTitle>
      <div className="space-y-4">
        {shots.map(({ shot }, i) => {
          const kf = a.data?.[`episode.${ep}.keyframes.${shot.id}.png`];
          const clip = a.data?.[`episode.${ep}.clips.${shot.id}.mp4`];
          return (
            <Card key={shot.id} className="grid items-center gap-5 p-4 md:grid-cols-[220px_auto_1fr_auto]">
              <Thumb image={kf?.current?.url} alt={shot.id}>
                <span className="absolute left-2 top-2 rounded-lg bg-black/60 px-2 py-0.5 font-mono text-[11px] font-bold">{i + 1}</span>
              </Thumb>
              <ArrowRight className="hidden h-5 w-5 text-zinc-600 md:block" />
              <div className="grid gap-4 md:grid-cols-[260px_1fr]">
                {clip?.current?.url ? <video src={clip.current.url} controls className="aspect-video w-full rounded-2xl bg-black" /> : <div className="checker grid aspect-video place-items-center rounded-2xl text-xs text-zinc-500">no clip yet</div>}
                <div>
                  <div className="flex items-center gap-2"><span className="font-mono text-xs font-bold text-violet-300">{shot.id}</span><Badge>{shot.move ?? "static"}</Badge><Badge>{shot.seconds ?? 5}s</Badge><StaleBadge a={clip} /></div>
                  <p className="mt-2 text-sm text-zinc-300">{shot.action ?? shot.keyframe}</p>
                </div>
              </div>
              <CostButton agent="animation_director" variant={clip?.current ? "glass" : "brand"} size="sm" disabled={!kf?.current || kf.stale} payload={{ episode: ep, shot: shot.id }} label={clip?.current ? "Re-animate" : "Animate"} />
            </Card>
          );
        })}
      </div>
    </div>
  );
}
