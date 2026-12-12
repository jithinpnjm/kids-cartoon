import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export const cn = (...v: ClassValue[]) => twMerge(clsx(v));

export const money = (usd?: number | null) =>
  usd == null ? "—" : usd === 0 ? "free" : usd < 0.01 ? `<$0.01` : `$${usd.toFixed(2)}`;

export const ago = (iso?: string | null) => {
  if (!iso) return "";
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return `${Math.floor(s / 86400)}d ago`;
};

/** Each character lends its colour to the UI (cards, chips, timeline lanes). */
const CHAR: Record<string, string> = {
  bobo: "#f87171", bruno: "#d4a373", max: "#fbbf24", mia: "#f472b6", pip: "#a5b4fc", narrator: "#5eead4",
};
export const charColor = (id: string) => {
  if (CHAR[id]) return CHAR[id];
  let h = 0;
  for (const c of id) h = (h * 31 + c.charCodeAt(0)) % 360;
  return `hsl(${h} 80% 72%)`;
};

export const titleCase = (s: string) => s.replace(/[-_]/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
