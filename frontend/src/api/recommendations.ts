/** Recommendations for learners and the administrators' algorithm lab. */

import { api } from "./client";
import type {
  AlgorithmDetail,
  LabCatalogue,
  ModelStatus,
  PreviewRequest,
  PreviewResult,
  RecommendationList,
  RecommendationSurface,
  RecommenderConfig,
  SimilarCourses,
} from "./types";

export const myRecommendations = (limit: number, signal?: AbortSignal) =>
  api.get<RecommendationList>(`/recommendations?limit=${String(limit)}`, signal);

export const similarCourses = (courseId: string, signal?: AbortSignal) =>
  api.get<SimilarCourses>(`/courses/${courseId}/similar`, signal);

/**
 * Tell the server a recommended course was opened. `keepalive` lets the
 * request finish even though the click navigates to another page.
 */
export const recordClick = (click: {
  course_id: string;
  algorithm: string;
  position: number;
  surface: RecommendationSurface;
}) => api.post<undefined>("/recommendations/clicks", click, { keepalive: true });

// --- Lab ---------------------------------------------------------------------------

export const labCatalogue = (signal?: AbortSignal) =>
  api.get<LabCatalogue>("/recommenders", signal);

export const algorithmDetail = (id: string, signal?: AbortSignal) =>
  api.get<AlgorithmDetail>(`/recommenders/${id}`, signal);

export const previewAlgorithm = (id: string, request: PreviewRequest) =>
  api.post<PreviewResult>(`/recommenders/${id}/preview`, request);

export const saveSettings = (settings: Pick<RecommenderConfig, "algorithm" | "parameters">) =>
  api.put<RecommenderConfig>("/recommenders/settings", settings);

export const modelStatus = (signal?: AbortSignal) =>
  api.get<ModelStatus | null>("/recommenders/model", signal);

export const prepareModel = () => api.post<ModelStatus | null>("/recommenders/model/prepare");
