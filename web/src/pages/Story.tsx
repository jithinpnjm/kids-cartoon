import { motion } from "framer-motion";
import { Camera, Clock, MessageCircle, Move, PenLine, ScrollText, Send, ShieldCheck, Volume2 } from "lucide-react";
import { useState } from "react";
import { linesOf, shotsOf, useArtifacts, useSubmit, type Script } from "@/api/hooks";
import { CostButton } from "@/components/studio/cost-button";
import { Empty, StaleBadge, VersionBadge } from "@/components/studio/media";
import { useEpisode } from "@/components/studio/shell";
import { Badge, CharChip } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, SectionTitle } from "@/components/ui/card";
import { Textarea } from "@/components/ui/field";
import { useBible } from "@/lib/cast";
import { charColor } from "@/lib/utils";

export function QABlock({ report, title }: { report: any; title: string }) {
  if (!report) return null;
  const tone = report.decision === "PASS" ? "green" : report.decision === "REJECT" ? "red" : "amber";
  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2 text-sm font-bold text-white"><ShieldCheck className="h-4 w-4 text-emerald-300" />{title}</div>
        <Badge tone={tone as any} dot>{report.decision}</Badge>
      </div>
      {report.summary && <p className="text-sm text-zinc-400">{report.summary}</p>}
      {Object.entries(report.scores ?? {}).map(([k, v]) => (
        <div key={k}>
          <div className="mb-1 flex justify-between text-[11px] text-zinc-400"><span className="capitalize">{k.replace(/_/g, " ")}</span><span>{String(v)}/10</span></div>
          <div className="h-1.5 overflow-hidden rounded-full bg-white/8"><motion.div initial={{ width: 0 }} animate={{ width: `${(Number(v) / 10) * 100}%` }} className="h-full rounded-full bg-brand" /></div>
        </div>
      ))}
      {(report.findings ?? []).map((f: any) => (
        <div key={f.finding_id} className="rounded-2xl bg-white/[0.04] p-3 text-xs ring-1 ring-white/5">
          <div className="mb-1 flex items-center gap-2"><Badge tone={f.severity === "critical" ? "red" : f.severity === "major" ? "amber" : "neutral"}>{f.severity}</Badge><span className="font-mono text-zinc-500">{f.target_id}</span></div>
          <div className="text-zinc-300">{f.description}</div>
        </div>
      ))}
    </div>
  );
}

export default function Story() {
  const ep = useEpisode();
  const a = useArtifacts(ep);
  const bible = useBible();
  const submit = useSubmit();
  const [ask, setAsk] = useState("");
  const art = a.data?.[`episode.${ep}.script`];
  const s = art?.current?.content as Script | undefined;
  const qa = a.data?.[`episode.${ep}.qa.story`]?.current?.content;
  const hasBrief = !!a.data?.[`episode.${ep}.brief`]?.current;
  const legacy = !s?.scenes?.length && !!s?.shots?.length;
  const runtime = shotsOf(s).reduce((t, x) => t + Number(x.shot.seconds ?? 5), 0);

  if (!s)
    return (
      <div className="space-y-6">
        <SectionTitle eyebrow="Step 2 · Story Architect" title="Story & Script" />
        <Empty icon={<ScrollText className="h-6 w-6" />} title="No script yet">
          {hasBrief ? "The brief is approved — let the Story Architect write the shot list." : "Approve a brief first."}
          {hasBrief && <div className="mt-4 flex justify-center"><CostButton agent="story_architect" payload={{ episode: ep }} label="Write the script" /></div>}
        </Empty>
      </div>
    );

  const scenes = s.scenes?.length ? s.scenes : [{ id: "all", description: "Shots", shots: s.shots ?? [] }];
  return (
    <div className="space-y-6">
      <SectionTitle eyebrow="Step 2 · Story Architect" title={s.title}>
        <StaleBadge a={art} /><VersionBadge a={art} />
        <Badge tone="sky"><Clock className="h-3 w-3" />{Math.round(runtime)}s{s.target_seconds ? ` / ${s.target_seconds}s` : ""}</Badge>
        {hasBrief && <CostButton agent="story_architect" variant="glass" payload={{ episode: ep }} label="Rewrite all" />}
      </SectionTitle>
      {s.logline && <p className="max-w-3xl text-lg text-zinc-300">{s.logline}</p>}

      <div className="grid gap-6 xl:grid-cols-[1fr_380px]">
        <div className="space-y-6">
          {scenes.map((sc, si) => (
            <div key={sc.id}>
              <div className="mb-3 flex items-center gap-3">
                <span className="grid h-8 w-8 place-items-center rounded-xl bg-brand font-black text-white">{si + 1}</span>
                <div>
                  <div className="font-display text-lg font-extrabold text-white">{sc.description || sc.id}</div>
                  {"location" in sc && sc.location && <div className="text-xs capitalize text-zinc-500">{sc.location}</div>}
                </div>
              </div>
              <div className="space-y-3">
                {sc.shots.map((sh, i) => (
                  <motion.div key={sh.id} initial={{ opacity: 0, x: -8 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: i * 0.03 }}>
                    <Card className="p-5">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-xs font-bold text-violet-300">{sh.id}</span>
                        {sh.camera && <Badge><Camera className="h-3 w-3" />{sh.camera}</Badge>}
                        {sh.move && <Badge><Move className="h-3 w-3" />{sh.move}</Badge>}
                        <Badge><Clock className="h-3 w-3" />{sh.seconds ?? 5}s</Badge>
                        {sh.transition && sh.transition !== "cut" && <Badge tone="pink">{sh.transition}</Badge>}
                        <span className="flex-1" />
                        {(sh.characters ?? []).map((c) => <CharChip key={c} id={c} name={bible.byId[c]?.name} color={charColor(c)} />)}
                      </div>
                      <p className="mt-3 text-[15px] leading-relaxed text-zinc-200">{sh.action ?? sh.keyframe}</p>
                      <div className="mt-3 space-y-2">
                        {linesOf(sh).map((d, k) => (
                          <div key={k} className="flex items-start gap-2">
                            <span className="mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-full text-[10px] font-black text-ink-950" style={{ background: charColor(d.who) }}>{d.who[0].toUpperCase()}</span>
                            <div className="rounded-2xl rounded-tl-md px-3.5 py-2 text-sm" style={{ background: `${charColor(d.who)}1f`, color: "#f4f4f5" }}>
                              <span className="mr-1.5 text-[11px] font-bold" style={{ color: charColor(d.who) }}>{bible.byId[d.who]?.name ?? d.who}</span>
                              “{d.text}”
                              {d.mode === "dub" && <Volume2 className="ml-1.5 inline h-3 w-3 text-zinc-500" />}
                            </div>
                          </div>
                        ))}
                      </div>
                      {sh.sfx && <div className="mt-2 text-xs text-zinc-500">♪ {sh.sfx}</div>}
                    </Card>
                  </motion.div>
                ))}
              </div>
            </div>
          ))}
        </div>

        <div className="space-y-5 xl:sticky xl:top-24 xl:self-start">
          <Card className="p-5">
            <div className="mb-3 flex items-center gap-2 font-bold text-white"><PenLine className="h-4 w-4 text-violet-300" />Ask for a change</div>
            {legacy ? <p className="text-sm text-zinc-400">This is an older pipeline script. Revisions work on Studio-format episodes.</p> : (
              <>
                <Textarea value={ask} onChange={(e) => setAsk(e.target.value)} placeholder="In sc1_sh2 Max should jump into a puddle and giggle." />
                <p className="mt-2 text-xs text-zinc-500">Only what you ask for changes; the rest stays as approved. You'll see exactly which fields changed before approving.</p>
                <Button variant="brand" className="mt-3 w-full" disabled={ask.length < 5} loading={submit.isPending}
                  onClick={() => submit.mutate({ agent_id: "story_architect", payload: { episode: ep, instruction: ask } }, { onSuccess: () => setAsk("") })}>
                  <Send className="h-4 w-4" />Send to Story Architect
                </Button>
              </>
            )}
          </Card>
          <Card className="p-5">
            {qa ? <QABlock report={qa} title="Story QA" /> : <div className="flex items-center gap-2 text-sm text-zinc-400"><MessageCircle className="h-4 w-4" />No story review yet.</div>}
            {!legacy && (qa as any)?.findings?.length > 0 && (
              <Button variant="brand" className="mt-4 w-full" loading={submit.isPending}
                onClick={() => submit.mutate({ agent_id: "story_architect", payload: { episode: ep, instruction:
                  "Fix these reviewer findings, changing only what is needed:\n" + (qa as any).findings.map((f: any) => `- [${f.severity}] ${f.target_id}: ${f.description}`).join("\n") } })}>
                <PenLine className="h-4 w-4" />Fix {(qa as any).findings.length} finding(s) with Story Architect
              </Button>
            )}
            {!legacy && <CostButton agent="story_qa" variant="soft" payload={{ episode: ep }} label={qa ? "Review again" : "Review the story"} className="mt-2 w-full" />}
          </Card>
        </div>
      </div>
    </div>
  );
}
