import { motion } from "framer-motion";
import { Check, Sparkles, Wand2 } from "lucide-react";
import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useEstimate, useSubmit } from "@/api/hooks";
import { Button } from "@/components/ui/button";
import { Card, SectionTitle } from "@/components/ui/card";
import { Field, Input, Textarea } from "@/components/ui/field";
import { useBible } from "@/lib/cast";
import { cn, money } from "@/lib/utils";

const slugify = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 40);
const LENGTHS = [30, 60, 120, 180, 300];

export default function NewEpisode() {
  const bible = useBible();
  const nav = useNavigate();
  const submit = useSubmit();
  const [title, setTitle] = useState("");
  const [idea, setIdea] = useState("");
  const [lesson, setLesson] = useState("");
  const [secs, setSecs] = useState(60);
  const [cast, setCast] = useState<string[]>(["bobo", "max"]);
  const [locs, setLocs] = useState<string[]>(["garden"]);
  const [n, setN] = useState(1);
  const slug = `ep${String(n).padStart(2, "0")}-${slugify(title) || "untitled"}`;
  const payload = useMemo(() => ({ episode: slug, title, idea, lesson, target_seconds: secs, characters: cast, locations: locs }), [slug, title, idea, lesson, secs, cast, locs]);
  const ok = title.length > 1 && idea.length >= 10 && cast.length > 0;
  const est = useEstimate("creative_director", payload, ok);
  const toggle = (arr: string[], set: (v: string[]) => void, id: string) => set(arr.includes(id) ? arr.filter((x) => x !== id) : [...arr, id]);

  return (
    <div className="space-y-6">
      <SectionTitle eyebrow="New episode" title="What's the story about?" />
      <div className="grid gap-6 xl:grid-cols-[1.3fr_1fr]">
        <Card className="space-y-5 p-6">
          <div className="grid gap-4 sm:grid-cols-[1fr_120px]">
            <Field label="Episode title"><Input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="The Apple Swing" /></Field>
            <Field label="Number"><Input type="number" min={1} value={n} onChange={(e) => setN(+e.target.value || 1)} /></Field>
          </div>
          <Field label="Your idea" hint="One to three sentences. The Creative Director turns this into a brief; you approve it before any script is written.">
            <Textarea value={idea} onChange={(e) => setIdea(e.target.value)} placeholder="Pip wants a turn on the apple-tree swing, but Bobo is swinging so happily…" />
          </Field>
          <Field label="Lesson (optional)"><Input value={lesson} onChange={(e) => setLesson(e.target.value)} placeholder="Taking turns makes play more fun" /></Field>
          <Field label="Length">
            <div className="flex flex-wrap gap-2">
              {LENGTHS.map((l) => (
                <button key={l} onClick={() => setSecs(l)} className={cn("rounded-full px-4 py-2 text-sm font-bold ring-1 transition", secs === l ? "bg-brand text-white ring-transparent" : "bg-white/5 text-zinc-300 ring-white/10 hover:bg-white/10")}>
                  {l < 60 ? `${l}s` : `${l / 60} min`}
                </button>
              ))}
            </div>
          </Field>
          <div className="font-mono text-xs text-zinc-500">id: {slug}</div>
        </Card>

        <div className="space-y-6">
          <Card className="p-6">
            <div className="mb-3 text-xs font-bold uppercase tracking-widest text-zinc-400">Cast</div>
            <div className="grid grid-cols-3 gap-3 sm:grid-cols-5 xl:grid-cols-3 2xl:grid-cols-5">
              {bible.chars.map((c) => {
                const on = cast.includes(c.id);
                return (
                  <motion.button key={c.id} whileHover={{ y: -3 }} whileTap={{ scale: 0.96 }} onClick={() => toggle(cast, setCast, c.id)}
                    className={cn("relative overflow-hidden rounded-2xl bg-white text-left ring-2 transition", on ? "" : "opacity-50 grayscale-[60%] ring-transparent")}
                    style={{ ["--tw-ring-color" as any]: on ? c.color : "transparent" }}>
                    {c.sheet && <img src={c.sheet} className="aspect-square w-full object-cover object-left-top" />}
                    <div className="py-1 text-center text-[11px] font-black text-ink-950" style={{ background: c.color }}>{c.name}</div>
                    {on && <span className="absolute right-1.5 top-1.5 grid h-5 w-5 place-items-center rounded-full bg-ink-950 text-white"><Check className="h-3 w-3" /></span>}
                  </motion.button>
                );
              })}
            </div>
          </Card>
          <Card className="p-6">
            <div className="mb-3 text-xs font-bold uppercase tracking-widest text-zinc-400">Places</div>
            <div className="grid grid-cols-2 gap-3">
              {bible.locs.map((l) => {
                const on = locs.includes(l.id);
                return (
                  <button key={l.id} onClick={() => toggle(locs, setLocs, l.id)} className={cn("relative overflow-hidden rounded-2xl ring-2 transition", on ? "ring-violet-400" : "opacity-50 ring-transparent")}>
                    {l.plate && <img src={l.plate} className="aspect-video w-full object-cover" />}
                    <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/80 p-2 text-left text-xs font-bold capitalize text-white">{l.id}</div>
                  </button>
                );
              })}
            </div>
          </Card>
          <Card className="flex items-center justify-between gap-4 p-6">
            <div className="text-sm text-zinc-400">
              Creative Director · <span className="text-white">{est.data?.model_id ?? "…"}</span>
              <div className="text-xs">Estimated {money(est.data?.estimated_cost_usd)}</div>
            </div>
            <Button variant="brand" size="lg" disabled={!ok} loading={submit.isPending}
              onClick={() => submit.mutate({ agent_id: "creative_director", payload }, { onSuccess: () => nav(`/ep/${slug}/brief`) })}>
              <Wand2 className="h-5 w-5" />Draft the brief
            </Button>
          </Card>
          {submit.error && <div className="text-sm text-rose-300">{(submit.error as Error).message}</div>}
          <p className="flex items-center gap-2 text-xs text-zinc-500"><Sparkles className="h-3.5 w-3.5" />Original characters only. No danger, no scary moments, short simple sentences.</p>
        </div>
      </div>
    </div>
  );
}
