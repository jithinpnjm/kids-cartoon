import { cn } from "@/lib/utils";

const tones = {
  neutral: "bg-white/8 text-zinc-300 ring-white/10",
  violet: "bg-violet-500/15 text-violet-200 ring-violet-400/25",
  green: "bg-emerald-500/15 text-emerald-200 ring-emerald-400/25",
  amber: "bg-amber-500/15 text-amber-200 ring-amber-400/30",
  red: "bg-rose-500/15 text-rose-200 ring-rose-400/30",
  sky: "bg-sky-500/15 text-sky-200 ring-sky-400/25",
  pink: "bg-pink-500/15 text-pink-200 ring-pink-400/25",
};
export type Tone = keyof typeof tones;

export function Badge({ tone = "neutral", className, children, dot }: { tone?: Tone; className?: string; children: React.ReactNode; dot?: boolean }) {
  return (
    <span className={cn("inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ring-1", tones[tone], className)}>
      {dot && <span className="h-1.5 w-1.5 rounded-full bg-current" />}
      {children}
    </span>
  );
}

export function CharChip({ id, name, color }: { id: string; name?: string; color: string }) {
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full py-0.5 pl-0.5 pr-2.5 text-[11px] font-semibold"
      style={{ background: `${color}22`, color, boxShadow: `inset 0 0 0 1px ${color}44` }}>
      <span className="grid h-4 w-4 place-items-center rounded-full text-[9px] font-black text-ink-950" style={{ background: color }}>
        {(name ?? id)[0]?.toUpperCase()}
      </span>
      {name ?? id}
    </span>
  );
}
