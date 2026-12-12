import { Download, Film, ListChecks, ShieldCheck } from "lucide-react";
import { useArtifacts, type Script } from "@/api/hooks";
import { CostButton } from "@/components/studio/cost-button";
import { useEpisode } from "@/components/studio/shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, SectionTitle } from "@/components/ui/card";
import { QABlock } from "./Story";

export default function FinalQA() {
  const ep = useEpisode();
  const a = useArtifacts(ep);
  const s = a.data?.[`episode.${ep}.script`]?.current?.content as Script | undefined;
  const final = Object.entries(a.data ?? {}).find(([k]) => k.startsWith(`episode.${ep}.final.`) && k.endsWith(".mp4"))?.[1];
  const story = a.data?.[`episode.${ep}.qa.story`]?.current?.content;
  const cont = a.data?.[`episode.${ep}.qa.continuity`]?.current?.content;
  return (
    <div className="space-y-6">
      <SectionTitle eyebrow="Step 8 · Executive Editor / QA" title="Final QA & Export">
        {s?.scenes?.length ? <CostButton agent="continuity_supervisor" variant="glass" payload={{ episode: ep }} label="Run continuity check" icon={<ShieldCheck className="h-4 w-4" />} /> : null}
      </SectionTitle>
      <div className="grid gap-6 xl:grid-cols-[1.5fr_1fr]">
        <Card className="overflow-hidden p-0">
          {final?.current?.url ? (
            <video src={final.current.url} controls className="aspect-video w-full bg-black" />
          ) : (
            <div className="checker grid aspect-video place-items-center text-zinc-500"><div className="text-center"><Film className="mx-auto mb-2 h-8 w-8" />No final render yet</div></div>
          )}
          <div className="flex items-center justify-between gap-3 p-5">
            <div>
              <div className="font-display text-lg font-black text-white">{s?.title ?? ep}</div>
              <div className="text-xs text-zinc-500">{final?.current ? `render v${final.current.version} · ${Math.round(Number(final.current.size_bytes ?? 0) / 1e6)} MB` : "FFmpeg render arrives in the next milestone"}</div>
            </div>
            {final?.current?.url && <a href={final.current.url} download><Button variant="brand"><Download className="h-4 w-4" />Download</Button></a>}
          </div>
        </Card>
        <div className="space-y-5">
          <Card className="p-5">{story ? <QABlock report={story} title="Story review" /> : <Placeholder label="Story review not run yet" />}</Card>
          <Card className="p-5">{cont ? <QABlock report={cont} title="Continuity" /> : <Placeholder label="Continuity check not run yet" />}</Card>
          <Card className="p-5">
            <div className="mb-2 flex items-center gap-2 font-bold text-white"><ListChecks className="h-4 w-4 text-violet-300" />Release checklist</div>
            <ul className="space-y-2 text-sm text-zinc-300">
              {["Every asset approved and up to date", "Critical findings block release", "You approve the exact render hash", "Audience: made for kids (YouTube)"].map((x) => (
                <li key={x} className="flex items-center gap-2"><Badge tone="neutral">·</Badge>{x}</li>
              ))}
            </ul>
          </Card>
        </div>
      </div>
    </div>
  );
}

const Placeholder = ({ label }: { label: string }) => <div className="text-sm text-zinc-500">{label}</div>;
