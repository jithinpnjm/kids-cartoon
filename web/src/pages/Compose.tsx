import { Clapperboard, Film, Mic2, Music2 } from "lucide-react";
import { linesOf, shotsOf, useArtifacts, type Script } from "@/api/hooks";
import { CostButton } from "@/components/studio/cost-button";
import { Empty, StaleBadge } from "@/components/studio/media";
import { useEpisode } from "@/components/studio/shell";
import { Badge } from "@/components/ui/badge";
import { Card, SectionTitle } from "@/components/ui/card";
import { Tip } from "@/components/ui/tooltip";
import { charColor } from "@/lib/utils";

const PX = 26; // pixels per second

export default function Compose() {
  const ep = useEpisode();
  const a = useArtifacts(ep);
  const s = a.data?.[`episode.${ep}.script`]?.current?.content as Script | undefined;
  const tlArt = a.data?.[`episode.${ep}.timeline`];
  if (!s) return <Empty icon={<Clapperboard className="h-6 w-6" />} title="No script yet">Write and approve the script first.</Empty>;
  let t = 0;
  const blocks = shotsOf(s).map(({ shot }) => {
    const d = Number(shot.seconds ?? 5);
    const b = { shot, start: t, d, kf: a.data?.[`episode.${ep}.keyframes.${shot.id}.png`], clip: a.data?.[`episode.${ep}.clips.${shot.id}.mp4`] };
    t += d;
    return b;
  });
  const total = t;
  const music = Object.entries(a.data ?? {}).filter(([k]) => k.startsWith(`episode.${ep}.music.`));
  const ticks = Array.from({ length: Math.ceil(total) + 1 }, (_, i) => i).filter((i) => i % 5 === 0);
  return (
    <div className="space-y-6">
      <SectionTitle eyebrow="Step 7 · Executive Editor" title="Compose">
        <StaleBadge a={tlArt} />
        {tlArt?.current ? <Badge tone="green" dot>timeline v{tlArt.current.version} approved</Badge> : <Badge>no timeline yet</Badge>}
        {s.scenes?.length ? <CostButton agent="executive_editor" payload={{ episode: ep }} label={tlArt ? "Rebuild timeline" : "Build timeline"} icon={<Clapperboard className="h-4 w-4" />} /> : null}
      </SectionTitle>

      <Card className="overflow-hidden p-0">
        <div className="flex items-center justify-between border-b border-white/8 px-5 py-3 text-xs text-zinc-400">
          <span className="font-bold text-white">{Math.round(total)}s · {blocks.length} shots</span>
          <span>{s.resolution ?? "720p"} · {s.aspect_ratio ?? "16:9"}</span>
        </div>
        <div className="overflow-x-auto p-5">
          <div style={{ width: total * PX + 120 }} className="relative space-y-3">
            <div className="relative ml-24 h-5 text-[10px] text-zinc-500">
              {ticks.map((x) => <span key={x} className="absolute -translate-x-1/2" style={{ left: x * PX }}>{x}s</span>)}
            </div>
            <Lane icon={<Film className="h-3.5 w-3.5" />} label="Video">
              {blocks.map((b) => (
                <Tip key={b.shot.id} label={`${b.shot.id} · ${b.d}s · ${b.clip?.current ? "clip" : b.kf?.current ? "still keyframe" : "missing"}`}>
                  <div className="absolute top-0 h-16 overflow-hidden rounded-xl ring-1 ring-white/15" style={{ left: b.start * PX, width: b.d * PX - 3 }}>
                    {b.kf?.current?.url ? <img src={b.kf.current.url} className="h-full w-full object-cover" /> : <div className="checker h-full w-full" />}
                    <span className="absolute bottom-1 left-1 rounded bg-black/60 px-1 font-mono text-[9px] font-bold">{b.shot.id}</span>
                    {!b.clip?.current && <span className="absolute right-1 top-1 rounded bg-amber-500/80 px-1 text-[9px] font-bold text-ink-950">still</span>}
                    {(b.kf?.stale || b.clip?.stale) && <span className="absolute inset-0 ring-2 ring-inset ring-amber-400" />}
                  </div>
                </Tip>
              ))}
            </Lane>
            <Lane icon={<Mic2 className="h-3.5 w-3.5" />} label="Dialogue">
              {blocks.flatMap((b) => linesOf(b.shot).map((d, i) => {
                const has = a.data?.[`episode.${ep}.audio.${b.shot.id}_${i}_${d.who}.wav`]?.current;
                const w = Math.min(b.d * PX - 6, Math.max(40, d.text.length * 4));
                return (
                  <Tip key={`${b.shot.id}${i}`} label={`${d.who}: “${d.text}”`}>
                    <div className="absolute top-2 h-10 truncate rounded-lg px-2 py-1 text-[10px] font-bold text-ink-950" style={{ left: b.start * PX + 4 + i * 8, width: w, background: has ? charColor(d.who) : `${charColor(d.who)}55` }}>
                      {d.who}
                    </div>
                  </Tip>
                );
              }))}
            </Lane>
            <Lane icon={<Music2 className="h-3.5 w-3.5" />} label="Music">
              {music.length ? <div className="absolute top-2 h-10 rounded-lg bg-gradient-to-r from-amber-400/70 to-emerald-400/60" style={{ left: 0, width: total * PX - 3 }}><span className="px-2 text-[10px] font-bold text-ink-950">{music.map(([k]) => k.split(".").slice(-2, -1)[0]).join(" · ")}</span></div>
                : <div className="absolute top-2 h-10 rounded-lg border border-dashed border-white/15 px-2 text-[10px] leading-10 text-zinc-500" style={{ width: total * PX - 3 }}>no music yet</div>}
            </Lane>
          </div>
        </div>
      </Card>
      <p className="text-sm text-zinc-500">The Executive Editor builds the edit list from approved, up-to-date clips (or keyframes as stills). Approve it, then render the final MP4 on the Final QA page (FFmpeg, free, on your Mac).</p>
    </div>
  );
}

function Lane({ icon, label, children }: { icon: React.ReactNode; label: string; children: React.ReactNode }) {
  return (
    <div className="flex items-start">
      <div className="flex w-24 shrink-0 items-center gap-1.5 pt-5 text-xs font-bold text-zinc-400">{icon}{label}</div>
      <div className="relative h-16 flex-1 rounded-2xl bg-white/[0.03]">{children}</div>
    </div>
  );
}
