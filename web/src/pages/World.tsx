import { motion } from "framer-motion";
import { Lock, Mic2, Unlock } from "lucide-react";
import { CostButton } from "@/components/studio/cost-button";
import { StaleBadge } from "@/components/studio/media";
import { Badge } from "@/components/ui/badge";
import { Card, SectionTitle } from "@/components/ui/card";
import { useBible } from "@/lib/cast";

export default function World() {
  const b = useBible();
  return (
    <div className="space-y-10">
      <SectionTitle eyebrow="Series bible" title="Characters & World" />
      {b.style?.style && (
        <Card className="p-6">
          <div className="text-xs font-bold uppercase tracking-widest text-violet-300">Art style</div>
          <p className="mt-2 text-zinc-300">{b.style.style}</p>
        </Card>
      )}
      <div className="grid gap-6 md:grid-cols-2 2xl:grid-cols-3">
        {b.chars.map((c, i) => (
          <motion.div key={c.id} initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.06 }}>
            <Card className="overflow-hidden p-0" glow={c.color}>
              <div className="relative bg-white">
                {c.sheet ? <img src={c.sheet} className="aspect-video w-full object-contain" /> : <div className="aspect-video" />}
                <div className="absolute inset-x-0 top-0 h-1.5" style={{ background: c.color }} />
                <div className="absolute left-3 top-4 flex gap-1.5">
                  <Badge tone={c.locked ? "violet" : "neutral"} className="bg-ink-950/80">{c.locked ? <Lock className="h-3 w-3" /> : <Unlock className="h-3 w-3" />}{c.locked ? "locked" : "editable"}</Badge>
                  <StaleBadge a={b.artifacts[`character.${c.id}.sheet`]} />
                </div>
              </div>
              <div className="space-y-3 p-5">
                <div className="flex items-center gap-3">
                  <span className="grid h-10 w-10 place-items-center rounded-2xl font-display text-lg font-black text-ink-950" style={{ background: c.color }}>{c.name[0]}</span>
                  <div>
                    <div className="font-display text-xl font-black text-white">{c.name}</div>
                    {c.voice?.tts && <div className="flex items-center gap-1 text-xs text-zinc-400"><Mic2 className="h-3 w-3" />{c.voice.tts} · {c.voice.style}</div>}
                  </div>
                </div>
                <p className="line-clamp-3 text-sm leading-relaxed text-zinc-400">{c.desc}</p>
                <div className="flex justify-end">
                  {c.locked ? <span className="text-xs text-zinc-500">Locked — the look stays the same in every episode</span>
                    : <CostButton agent="character_designer" variant="soft" size="sm" payload={{ character: c.id, mode: "sheet" }} label="New model sheet" />}
                </div>
              </div>
            </Card>
          </motion.div>
        ))}
      </div>
      <div>
        <h2 className="mb-4 font-display text-2xl font-black text-white">Places</h2>
        <div className="grid gap-6 md:grid-cols-2">
          {b.locs.map((l) => (
            <Card key={l.id} className="overflow-hidden p-0">
              <div className="relative">
                {l.plate ? <img src={l.plate} className="aspect-video w-full object-cover" /> : <div className="checker aspect-video" />}
                <div className="absolute inset-0 bg-gradient-to-t from-ink-950 via-transparent" />
                <div className="absolute bottom-4 left-5 font-display text-2xl font-black capitalize text-white">{l.name ?? l.id}</div>
                <div className="absolute left-4 top-4"><StaleBadge a={b.artifacts[`location.${l.id}.plate`]} /></div>
              </div>
              <div className="flex items-start justify-between gap-4 p-5">
                <p className="text-sm text-zinc-400">{l.desc}</p>
                <CostButton agent="environment_designer" variant="soft" size="sm" payload={{ location: l.id, mode: "plate" }} label="New plate" />
              </div>
            </Card>
          ))}
        </div>
      </div>
    </div>
  );
}
