import { SERIES, useArtifacts } from "@/api/hooks";
import { charColor } from "./utils";

export type Character = { id: string; name: string; desc: string; voice?: { tts?: string; style?: string }; locked?: boolean; sheet?: string | null; color: string; stale?: boolean };
export type Location = { id: string; name?: string; desc: string; plate?: string | null };

/** The series bible (characters, locations, style) from committed artifacts. */
export function useBible() {
  const q = useArtifacts(SERIES);
  const a = q.data ?? {};
  const chars: Character[] = [];
  const locs: Location[] = [];
  for (const [k, v] of Object.entries(a)) {
    const [kind, id, part] = k.split(".");
    if (kind === "character" && part === "spec" && v.current?.content) {
      const c = v.current.content as any;
      chars.push({ id, name: c.name, desc: c.desc, voice: c.voice, locked: c.locked, sheet: a[`character.${id}.sheet`]?.current?.url,
        color: charColor(id), stale: a[`character.${id}.sheet`]?.stale });
    }
    if (kind === "location" && part === "spec" && v.current?.content) {
      const l = v.current.content as any;
      locs.push({ id, name: l.name, desc: l.desc, plate: a[`location.${id}.plate`]?.current?.url });
    }
  }
  const style = (a["bible.style"]?.current?.content as any) ?? {};
  return { ...q, artifacts: a, chars, locs, style, byId: Object.fromEntries(chars.map((c) => [c.id, c])) as Record<string, Character> };
}
