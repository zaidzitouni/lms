/**
 * TanStack Query hooks for recommendations.
 *
 * Recommendations depend on the learner's interests, enrolments and
 * favourites: the hooks that change those invalidate `["recommendations"]`
 * (see `learning/queries.ts` and `auth/session.ts`), so the dashboard is
 * fresh the next time it is shown.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import * as recommendations from "@/api/recommendations";
import type { ModelStatus, PreviewRequest, RecommenderConfig } from "@/api/types";

export const recommendationKeys = {
  all: ["recommendations"] as const,
  mine: (limit: number) => ["recommendations", "mine", limit] as const,
  similar: (courseId: string) => ["recommendations", "similar", courseId] as const,
  lab: ["recommender-lab"] as const,
  detail: (id: string) => ["recommender-lab", "detail", id] as const,
  model: ["recommender-lab", "model"] as const,
};

export function useMyRecommendations(limit = 6, enabled = true) {
  return useQuery({
    queryKey: recommendationKeys.mine(limit),
    queryFn: ({ signal }) => recommendations.myRecommendations(limit, signal),
    enabled,
  });
}

export function useSimilarCourses(courseId: string | undefined) {
  return useQuery({
    queryKey: recommendationKeys.similar(courseId ?? ""),
    queryFn: ({ signal }) => recommendations.similarCourses(courseId ?? "", signal),
    enabled: Boolean(courseId),
    // The catalogue's text changes rarely: no need to refetch on every visit.
    staleTime: 5 * 60_000,
  });
}

// --- Lab -----------------------------------------------------------------------------

export function useLabCatalogue() {
  return useQuery({
    queryKey: recommendationKeys.lab,
    queryFn: ({ signal }) => recommendations.labCatalogue(signal),
  });
}

export function useAlgorithmDetail(id: string | null) {
  return useQuery({
    queryKey: recommendationKeys.detail(id ?? ""),
    queryFn: ({ signal }) => recommendations.algorithmDetail(id ?? "", signal),
    enabled: id !== null,
    staleTime: Infinity, // source code changes only with a new version of the API
  });
}

export function usePreview(algorithm: string) {
  return useMutation({
    mutationFn: (request: PreviewRequest) => recommendations.previewAlgorithm(algorithm, request),
  });
}

export function useSaveSettings() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (settings: Pick<RecommenderConfig, "algorithm" | "parameters">) =>
      recommendations.saveSettings(settings),
    onSuccess: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: recommendationKeys.lab }),
        client.invalidateQueries({ queryKey: recommendationKeys.all }),
      ]),
  });
}

/** While the model loads, ask the server every two seconds. */
export function useModelStatus(initial: ModelStatus | null | undefined) {
  return useQuery({
    queryKey: recommendationKeys.model,
    queryFn: ({ signal }) => recommendations.modelStatus(signal),
    initialData: initial,
    refetchInterval: (query) => (query.state.data?.state === "loading" ? 2000 : false),
  });
}

export function usePrepareModel() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: recommendations.prepareModel,
    onSuccess: (status) => {
      client.setQueryData(recommendationKeys.model, status);
    },
  });
}
