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
