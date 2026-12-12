import { AudioLines, BadgeCheck, Brush, Clapperboard as Reel, Clapperboard, Film, Globe2, LayoutGrid, Music2, PenLine, ScanEye, Search, Sparkles, UserRound, type LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";

export const AGENT_LOOK: Record<string, { icon: LucideIcon; from: string; to: string; short: string }> = {
  creative_director: { icon: Sparkles, from: "#a78bfa", to: "#f472b6", short: "Creative" },
  story_architect: { icon: PenLine, from: "#818cf8", to: "#a78bfa", short: "Story" },
  story_qa: { icon: Search, from: "#60a5fa", to: "#818cf8", short: "Story QA" },
  character_designer: { icon: UserRound, from: "#f472b6", to: "#fb923c", short: "Characters" },
  environment_designer: { icon: Globe2, from: "#34d399", to: "#22d3ee", short: "World" },
  storyboard_director: { icon: LayoutGrid, from: "#fbbf24", to: "#f472b6", short: "Storyboard" },
  visual_artist: { icon: Brush, from: "#fb7185", to: "#fbbf24", short: "Visuals" },
  animation_director: { icon: Film, from: "#38bdf8", to: "#a78bfa", short: "Animation" },
  voice_director: { icon: AudioLines, from: "#2dd4bf", to: "#38bdf8", short: "Voices" },
  sound_designer: { icon: Music2, from: "#facc15", to: "#34d399", short: "Music" },
  continuity_supervisor: { icon: ScanEye, from: "#94a3b8", to: "#818cf8", short: "Continuity" },
  executive_editor: { icon: Clapperboard, from: "#f59e0b", to: "#ef4444", short: "Editor" },
  renderer: { icon: Reel, from: "#64748b", to: "#0ea5e9", short: "Renderer" },
  final_qa: { icon: BadgeCheck, from: "#10b981", to: "#6366f1", short: "Final QA" },
};

export function AgentAvatar({ id, size = 36, className }: { id: string; size?: number; className?: string }) {
  const l = AGENT_LOOK[id] ?? { icon: Sparkles, from: "#a78bfa", to: "#f472b6" };
  const I = l.icon;
  return (
    <span className={cn("grid shrink-0 place-items-center rounded-2xl text-white shadow-lg", className)}
      style={{ width: size, height: size, backgroundImage: `linear-gradient(135deg, ${l.from}, ${l.to})`, boxShadow: `0 8px 24px -10px ${l.to}` }}>
      <I style={{ width: size * 0.5, height: size * 0.5 }} strokeWidth={2.2} />
    </span>
  );
}
