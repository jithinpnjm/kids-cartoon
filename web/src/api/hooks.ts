import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type ArtifactOut, type JobOut, type ProposalOut } from "./client";

export const SERIES = "sunny-pets";

export type Project = { id: string; kind: "series" | "episode"; slug: string; title: string; current_revision: number };
export type Budget = { month_spent_usd: number; month_reserved_usd: number; caps: { job_usd: number; episode_usd: number; month_usd: number } };
export type Agent = {
  id: string; name: string; capability: string; owns: string; must_not: string; priority: string;
  prompt_version: string; prompt_sha256: string; model_id: string | null; model_error: string | null; compatible_models: string[];
};
export type Model = {
  model_id: string; provider: string; api_version: string; capabilities: string[]; preview: boolean; status: string;
  price: Record<string, unknown>; last_verified_at: string | null;
};
export type Shot = {
  id: string; camera?: string; move?: string; seconds?: number; transition?: string; characters?: string[];
  action?: string; keyframe?: string; dialogue?: { who: string; text: string; mode?: string }[];
  lines?: { who: string; text: string; at?: number }[]; sfx?: string;
};
export type Scene = { id: string; location?: string; description?: string; shots: Shot[] };
export type Script = {
  id: string; title: string; logline?: string; idea?: string; lesson?: string; target_seconds?: number;
  resolution?: string; aspect_ratio?: string; scenes?: Scene[]; shots?: Shot[]; music?: { cues?: { id: string; prompt: string }[] } | Record<string, any>;
};

export const useProjects = () => useQuery({ queryKey: ["projects"], queryFn: () => api<Project[]>("/projects") });
export const useStatus = () => useQuery({ queryKey: ["status"], queryFn: () => api<any>("/status"), refetchInterval: 5000 });
export const useBudget = () => useQuery({ queryKey: ["budget"], queryFn: () => api<Budget>("/budget"), refetchInterval: 8000 });
export const useAgents = () => useQuery({ queryKey: ["agents"], queryFn: () => api<Agent[]>("/agents") });
export const useModels = () => useQuery({ queryKey: ["models"], queryFn: () => api<Model[]>("/models") });
export const useJobs = () => useQuery({ queryKey: ["jobs"], queryFn: () => api<JobOut[]>("/jobs?limit=200"), refetchInterval: 2000 });
export const useProposals = (status = "open") =>
  useQuery({ queryKey: ["proposals", status], queryFn: () => api<ProposalOut[]>(`/proposals?status=${status}`), refetchInterval: 3000 });

export const useArtifacts = (slug?: string) =>
  useQuery({
    queryKey: ["artifacts", slug],
    enabled: !!slug,
    refetchInterval: 4000,
    queryFn: async () => {
      const list = await api<ArtifactOut[]>(`/projects/${slug}/artifacts`);
      return Object.fromEntries(list.map((a) => [a.logical_key, a])) as Record<string, ArtifactOut>;
    },
  });

export type Progress = { episode: string; steps: { id: string; label: string; agent: string; done: boolean }[]; next: { id: string; label: string; agent: string } | null };
export const useProgress = (slug?: string) =>
  useQuery({ queryKey: ["progress", slug], enabled: !!slug, refetchInterval: 4000, queryFn: () => api<Progress>(`/projects/${slug}/progress`) });

export function shotsOf(s?: Script | null): { scene?: Scene; shot: Shot }[] {
  if (!s) return [];
  if (s.scenes?.length) return s.scenes.flatMap((scene) => scene.shots.map((shot) => ({ scene, shot })));
  return (s.shots ?? []).map((shot) => ({ shot }));
}
export const linesOf = (sh: Shot) =>
  (sh.dialogue ?? sh.lines?.map((l) => ({ who: l.who, text: l.text, mode: "dub" })) ?? []) as { who: string; text: string; mode?: string }[];

export function useEstimate(agent_id: string, payload: Record<string, unknown>, enabled = true) {
  return useQuery({
    queryKey: ["estimate", agent_id, payload],
    enabled,
    retry: false,
    queryFn: () => api<{ estimated_cost_usd: number; model_id: string; provider: string }>("/estimate", {
      method: "POST", json: { agent_id, payload },
    }),
  });
}

export function useInvalidateAll() {
  const qc = useQueryClient();
  return () => {
    for (const k of ["jobs", "proposals", "artifacts", "status", "budget", "agents", "projects", "models", "progress", "estimate"]) qc.invalidateQueries({ queryKey: [k] });
  };
}

export function useSubmit() {
  const inv = useInvalidateAll();
  return useMutation({
    mutationFn: (b: { agent_id: string; payload: Record<string, unknown>; rerun?: boolean }) =>
      api<JobOut>("/jobs", { method: "POST", json: { ...b, confirm_cost: true } }),
    onSuccess: inv,
  });
}

export function useDecide() {
  const inv = useInvalidateAll();
  return useMutation({
    mutationFn: ({ p, approve, comment }: { p: ProposalOut; approve: boolean; comment?: string }) =>
      approve
        ? api(`/proposals/${p.id}/approve`, { method: "POST", json: { hashes: p.versions.map((v: any) => v.content_hash), reviewer: "director", comment: comment ?? "" } })
        : api(`/proposals/${p.id}/reject`, { method: "POST", json: { reviewer: "director", comment: comment ?? "" } }),
    onSuccess: inv,
  });
}

export function useJobAction() {
  const inv = useInvalidateAll();
  return useMutation({
    mutationFn: ({ id, action }: { id: string; action: "confirm" | "cancel" }) => api(`/jobs/${id}/${action}`, { method: "POST" }),
    onSuccess: inv,
  });
}
