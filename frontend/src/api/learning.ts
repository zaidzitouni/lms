/** Endpoints of the learner side: catalogue, courses, lessons, progress. */

import { api } from "./client";
import type {
  CatalogueSort,
  CourseDetail,
  CourseProgress,
  CourseSummary,
  EnrollmentResponse,
  LearnerLevel,
  LessonDetail,
  MediaLink,
  MyCourse,
  Page,
  QuizResult,
  WatchReport,
  WatchState,
} from "./types";

export interface CatalogueQuery {
  q?: string;
  topic?: string;
  level?: LearnerLevel;
  sort?: CatalogueSort;
  offset?: number;
  limit?: number;
}

/** `{ q: "python", topic: undefined }` -> `"?q=python"` (empty values are left out). */
export function toQueryString(params: object): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") search.set(key, String(value));
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

export const listCourses = (query: CatalogueQuery, signal?: AbortSignal) =>
  api.get<Page<CourseSummary>>(`/courses${toQueryString(query)}`, signal);

export const listTopics = (signal?: AbortSignal) => api.get<string[]>("/courses/topics", signal);

export const getCourse = (slug: string, signal?: AbortSignal) =>
  api.get<CourseDetail>(`/courses/slug/${encodeURIComponent(slug)}`, signal);

export const enroll = (courseId: string) =>
  api.put<EnrollmentResponse>(`/courses/${courseId}/enrollment`);
export const unenroll = (courseId: string) => api.delete(`/courses/${courseId}/enrollment`);

export const myCourses = (signal?: AbortSignal) => api.get<MyCourse[]>("/me/courses", signal);

export const getLesson = (lessonId: string, signal?: AbortSignal) =>
  api.get<LessonDetail>(`/lessons/${lessonId}`, signal);

export const setLessonCompleted = (lessonId: string, completed: boolean) =>
  api.put<CourseProgress>(`/lessons/${lessonId}/progress`, { completed });

export const getMediaLink = (lessonId: string, signal?: AbortSignal) =>
  api.get<MediaLink>(`/lessons/${lessonId}/media`, signal);

export const reportWatch = (lessonId: string, report: WatchReport, keepalive = false) =>
  api.post<WatchState>(`/lessons/${lessonId}/watch`, report, { keepalive });

export const setFavorite = (courseId: string, favorite: boolean) =>
  favorite
    ? api.put<{ favorite: boolean }>(`/courses/${courseId}/favorite`)
    : api.delete<{ favorite: boolean }>(`/courses/${courseId}/favorite`);

export const myFavorites = (signal?: AbortSignal) =>
  api.get<CourseSummary[]>("/me/favorites", signal);

export const setFeedback = (lessonId: string, useful: boolean | null) =>
  api.put<{ useful: boolean | null }>(`/lessons/${lessonId}/feedback`, { useful });

/** Grade a quiz; enrolled learners get an attempt recorded. */
export const submitQuiz = (
  lessonId: string,
  answers: { question_id: string; option_ids: string[] }[],
) => api.post<QuizResult>(`/lessons/${lessonId}/quiz/attempts`, { answers });
