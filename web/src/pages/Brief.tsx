import { Lightbulb, ShieldCheck, Sparkles, Target, Timer } from "lucide-react";
import { Link } from "react-router-dom";
import { useArtifacts } from "@/api/hooks";
import { CostButton } from "@/components/studio/cost-button";
import { Empty, StaleBadge, VersionBadge } from "@/components/studio/media";
import { useEpisode } from "@/components/studio/shell";
import { CharChip } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, SectionTitle } from "@/components/ui/card";
import { useBible } from "@/lib/cast";

export default function Brief() {
  const ep = useEpisode();
  const a = useArtifacts(ep);
  const bible = useBible();
  const art = a.data?.[`episode.${ep}.brief`];
  const b = art?.current?.content as any;
  if (!b)
    return (
      <div className="space-y-6">
        <SectionTitle eyebrow="Step 1" title="Creative brief" />
        <Empty icon={<Sparkles className="h-6 w-6" />} title="No approved brief yet">
          {a.data?.[`episode.${ep}.script`] ? "This episode was made before StoryForge — its script is already approved, so you can go straight to the story." : "Start from an idea and the Creative Director drafts the brief for you to approve."}
          <div className="mt-4 flex justify-center gap-2">
            <Link to="/new"><Button variant="brand">New episode from an idea</Button></Link>
            <Link to={`/ep/${ep}/story`}><Button>Open the story</Button></Link>
          </div>
        </Empty>
      </div>
    );
  return (
    <div className="space-y-6">
      <SectionTitle eyebrow="Step 1 · Creative Director" title={b.title}>
        <StaleBadge a={art} /><VersionBadge a={art} />
        <CostButton agent="creative_director" variant="glass" label="Redo brief"
          payload={{ episode: ep, title: b.title, idea: b.idea, lesson: b.lesson, target_seconds: b.target_seconds, characters: b.characters, locations: b.locations }} />
        <Link to={`/ep/${ep}/story`}><Button variant="brand">Continue to story</Button></Link>
      </SectionTitle>
      <div className="grid gap-5 lg:grid-cols-3">
        <Card className="p-7 lg:col-span-2">
          <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-widest text-violet-300"><Lightbulb className="h-4 w-4" />The idea</div>
          <p className="mt-3 font-display text-2xl font-bold leading-snug text-white">{b.idea}</p>
          <div className="mt-6 grid gap-4 sm:grid-cols-3">
            <div className="rounded-3xl bg-white/[0.04] p-4"><Target className="mb-2 h-5 w-5 text-pink-300" /><div className="text-xs text-zinc-500">Lesson</div><div className="font-bold text-white">{b.lesson || "—"}</div></div>
            <div className="rounded-3xl bg-white/[0.04] p-4"><Timer className="mb-2 h-5 w-5 text-amber-300" /><div className="text-xs text-zinc-500">Length</div><div className="font-bold text-white">{b.target_seconds}s · ages {b.audience_age}</div></div>
            <div className="rounded-3xl bg-white/[0.04] p-4"><Sparkles className="mb-2 h-5 w-5 text-sky-300" /><div className="text-xs text-zinc-500">Tone</div><div className="font-bold text-white">{b.tone}</div></div>
          </div>
        </Card>
        <Card className="space-y-5 p-7">
          <div>
            <div className="mb-2 text-xs font-bold uppercase tracking-widest text-zinc-400">Cast</div>
            <div className="flex flex-wrap gap-2">{(b.characters ?? []).map((c: string) => <CharChip key={c} id={c} name={bible.byId[c]?.name} color={bible.byId[c]?.color ?? "#a78bfa"} />)}</div>
          </div>
          <div>
            <div className="mb-2 text-xs font-bold uppercase tracking-widest text-zinc-400">Places</div>
            <div className="flex flex-wrap gap-2">{(b.locations ?? []).map((l: string) => <span key={l} className="rounded-full bg-white/8 px-3 py-1 text-xs font-semibold capitalize">{l}</span>)}</div>
          </div>
          <div>
            <div className="mb-2 flex items-center gap-1.5 text-xs font-bold uppercase tracking-widest text-zinc-400"><ShieldCheck className="h-3.5 w-3.5" />Rules</div>
            <ul className="space-y-1.5 text-sm text-zinc-300">{(b.constraints ?? []).map((c: string) => <li key={c} className="flex gap-2"><span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-emerald-400" />{c}</li>)}</ul>
          </div>
        </Card>
      </div>
    </div>
  );
}
