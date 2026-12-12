import { AudioLines, Music2 } from "lucide-react";
import { linesOf, shotsOf, useArtifacts, type Script } from "@/api/hooks";
import { CostButton } from "@/components/studio/cost-button";
import { Empty, StaleBadge, Waveform } from "@/components/studio/media";
import { useEpisode } from "@/components/studio/shell";
import { CharChip } from "@/components/ui/badge";
import { Card, SectionTitle } from "@/components/ui/card";
import { useBible } from "@/lib/cast";
import { charColor } from "@/lib/utils";

export default function Audio() {
  const ep = useEpisode();
  const a = useArtifacts(ep);
  const bible = useBible();
  const s = a.data?.[`episode.${ep}.script`]?.current?.content as Script | undefined;
  if (!s) return <Empty icon={<AudioLines className="h-6 w-6" />} title="No script yet">Write and approve the script first.</Empty>;
  const cues: { id: string; prompt: string }[] = (s.music as any)?.cues ?? [];
  const musicKeys = Object.keys(a.data ?? {}).filter((k) => k.startsWith(`episode.${ep}.music.`));
  const extra = musicKeys.filter((k) => !cues.some((c) => k === `episode.${ep}.music.${c.id}.mp3`));
  return (
    <div className="space-y-8">
      <SectionTitle eyebrow="Step 6 · Voice Director + Sound Designer" title="Audio Studio" />
      <div className="grid gap-6 xl:grid-cols-[1.4fr_1fr]">
        <div className="space-y-4">
          {shotsOf(s).filter(({ shot }) => linesOf(shot).length).map(({ shot }) => (
            <Card key={shot.id} className="p-5">
              <div className="mb-3 font-mono text-xs font-bold text-violet-300">{shot.id}</div>
              <div className="space-y-4">
                {linesOf(shot).map((d, i) => {
                  const art = a.data?.[`episode.${ep}.audio.${shot.id}_${i}_${d.who}.wav`];
                  const v = d.who === "narrator" ? bible.style?.narrator?.voice : bible.byId[d.who]?.voice;
                  return (
                    <div key={i}>
                      <div className="mb-2 flex flex-wrap items-center gap-2">
                        <CharChip id={d.who} name={bible.byId[d.who]?.name ?? (d.who === "narrator" ? "Narrator" : d.who)} color={charColor(d.who)} />
                        <span className="text-sm text-zinc-200">“{d.text}”</span>
                        <span className="text-[11px] text-zinc-500">{v?.tts} · {v?.style}</span>
                        <span className="flex-1" />
                        <StaleBadge a={art} />
                        <CostButton agent="voice_director" variant="glass" size="sm" payload={{ episode: ep, shot: shot.id, line: i }} label={art?.current ? "Re-record" : "Record"} />
                      </div>
                      <Waveform src={art?.current?.url} color={charColor(d.who)} />
                    </div>
                  );
                })}
              </div>
            </Card>
          ))}
        </div>
        <div className="space-y-4 xl:sticky xl:top-24 xl:self-start">
          <Card className="p-5">
            <div className="mb-4 flex items-center gap-2 font-bold text-white"><Music2 className="h-4 w-4 text-amber-300" />Music</div>
            <div className="space-y-5">
              {cues.map((c) => {
                const art = a.data?.[`episode.${ep}.music.${c.id}.mp3`];
                return (
                  <div key={c.id}>
                    <div className="mb-2 flex items-start gap-2">
                      <span className="font-mono text-xs font-bold text-amber-300">{c.id}</span>
                      <span className="flex-1 text-sm text-zinc-300">{c.prompt}</span>
                      <CostButton agent="sound_designer" variant="glass" size="sm" payload={{ episode: ep, cue: c.id }} label={art?.current ? "Redo" : "Compose"} />
                    </div>
                    <Waveform src={art?.current?.url} color="#fbbf24" />
                  </div>
                );
              })}
              {extra.map((k) => <div key={k}><div className="mb-2 font-mono text-xs text-zinc-400">{k.split(".").slice(-2).join(".")}</div><Waveform src={a.data?.[k]?.current?.url} color="#fbbf24" /></div>)}
              {!cues.length && !extra.length && <p className="text-sm text-zinc-500">The script has no music cues.</p>}
            </div>
          </Card>
        </div>
      </div>
    </div>
  );
}
