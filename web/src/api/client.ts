import type { components } from "./schema";

export type JobOut = components["schemas"]["JobOut"];
export type ProposalOut = components["schemas"]["ProposalOut"];
export type ArtifactOut = components["schemas"]["ArtifactOut"];
export type VersionOut = components["schemas"]["VersionOut"];

const KEY = "storyforge.token";

/** The runtime prints http://127.0.0.1:8765/#token=...; we keep it for this tab only and clean the URL. */
export function initToken() {
  const m = location.hash.match(/token=([^&]+)/);
  if (m) {
    sessionStorage.setItem(KEY, decodeURIComponent(m[1]));
    history.replaceState(null, "", location.pathname + location.search);
  }
  return sessionStorage.getItem(KEY);
}
export const setToken = (t: string) => sessionStorage.setItem(KEY, t.trim());
export const hasToken = () => !!sessionStorage.getItem(KEY);

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export async function api<T = any>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const headers: Record<string, string> = { Authorization: `Bearer ${sessionStorage.getItem(KEY) ?? ""}` };
  if (init.json !== undefined) headers["Content-Type"] = "application/json";
  const r = await fetch(`/api${path}`, {
    ...init,
    headers: { ...headers, ...(init.headers as Record<string, string>) },
    body: init.json !== undefined ? JSON.stringify(init.json) : init.body,
  });
  if (!r.ok) {
    let msg = r.statusText;
    try {
      const b = await r.json();
      msg = typeof b.detail === "string" ? b.detail : JSON.stringify(b.detail ?? b);
    } catch { /* not json */ }
    throw new ApiError(r.status, msg);
  }
  return r.status === 204 ? (undefined as T) : r.json();
}
