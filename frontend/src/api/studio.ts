/** Endpoints of the studio (authoring), analytics and administration. */

import { ApiError, api } from "./client";
import { toQueryString } from "./learning";
import type {
  AdminUser,
  CourseAnalytics,
  CourseFields,
  CourseStatus,
  Heatmap,
  LessonKind,
  Overview,
  Page,
  QuizEdit,
  StudioCourse,
  StudioCourseListItem,
  StudioQuiz,
  UploadTicket,
  UserRole,
} from "./types";

// --- Courses and structure --------------------------------------------------------

export const listStudioCourses = (signal?: AbortSignal) =>
  api.get<Page<StudioCourseListItem>>("/studio/courses?limit=100", signal);
export const getStudioCourse = (id: string, signal?: AbortSignal) =>
  api.get<StudioCourse>(`/studio/courses/${id}`, signal);
export const createCourse = (fields: CourseFields) =>
  api.post<StudioCourse>("/studio/courses", fields);
export const updateCourse = (id: string, changes: Partial<CourseFields> & { slug?: string }) =>
  api.patch<StudioCourse>(`/studio/courses/${id}`, changes);
export const setCourseStatus = (id: string, status: CourseStatus) =>
  api.put<StudioCourse>(`/studio/courses/${id}/status`, { status });
export const deleteCourse = (id: string) => api.delete(`/studio/courses/${id}`);
export const setCourseOwner = (id: string, ownerId: string) =>
  api.put<StudioCourse>(`/studio/courses/${id}/owner`, { owner_id: ownerId });

export const addModule = (courseId: string, title: string) =>
  api.post<StudioCourse>(`/studio/courses/${courseId}/modules`, { title });
export const updateModule = (id: string, changes: { title?: string; description?: string }) =>
  api.patch<StudioCourse>(`/studio/modules/${id}`, changes);
export const deleteModule = (id: string) => api.delete<StudioCourse>(`/studio/modules/${id}`);
export const reorderModules = (courseId: string, ids: string[]) =>
  api.put<StudioCourse>(`/studio/courses/${courseId}/modules/order`, { ids });

export const addLesson = (moduleId: string, lesson: { title: string; kind: LessonKind }) =>
  api.post<StudioCourse>(`/studio/modules/${moduleId}/lessons`, lesson);
export const updateLesson = (
  id: string,
  changes: { title?: string; body?: string; estimated_minutes?: number },
) => api.patch<StudioCourse>(`/studio/lessons/${id}`, changes);
export const deleteLesson = (id: string) => api.delete<StudioCourse>(`/studio/lessons/${id}`);
export const reorderLessons = (moduleId: string, ids: string[]) =>
  api.put<StudioCourse>(`/studio/modules/${moduleId}/lessons/order`, { ids });

// --- Files ----------------------------------------------------------------------------

export const requestUpload = (lessonId: string, file: File) =>
  api.post<UploadTicket>(`/studio/lessons/${lessonId}/media/uploads`, {
    filename: file.name,
    content_type: file.type,
    size_bytes: file.size,
  });
export const completeUpload = (assetId: string) =>
  api.post<StudioCourse>(`/studio/media/${assetId}/complete`);
export const removeMedia = (lessonId: string) =>
  api.delete<StudioCourse>(`/studio/lessons/${lessonId}/media`);

export const UPLOAD_FAILED =
  "L’envoi du fichier a échoué. Vérifiez votre connexion puis réessayez.";

/**
 * Send a file straight to object storage with the signed form of `ticket`.
 *
 * `fetch` cannot report upload progress; XMLHttpRequest can, through its
 * `upload.onprogress` event, so it is used for this one request. The form
 * fields must come first and the file last: the storage reads the policy
 * before the content.
 */
export function uploadToStorage(
  ticket: UploadTicket,
  file: File,
  onProgress: (fraction: number) => void,
  signal?: AbortSignal,
): Promise<void> {
  return new Promise((resolve, reject) => {
    const form = new FormData();
    for (const [name, value] of Object.entries(ticket.fields)) form.append(name, value);
    form.append("file", file);

    const request = new XMLHttpRequest();
    request.open("POST", ticket.upload_url);
    request.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress(event.loaded / event.total);
    };
    request.onload = () => {
      if (request.status >= 200 && request.status < 300) resolve();
      else reject(new ApiError(request.status, "upload_failed", UPLOAD_FAILED));
    };
    request.onerror = () => {
      reject(new ApiError(0, "upload_failed", UPLOAD_FAILED));
    };
    request.onabort = () => {
      reject(new DOMException("Envoi annulé.", "AbortError"));
    };
    signal?.addEventListener("abort", () => {
      request.abort();
    });
    request.send(form);
  });
}

// --- Quizzes -----------------------------------------------------------------------------

export const getStudioQuiz = (lessonId: string, signal?: AbortSignal) =>
  api.get<StudioQuiz>(`/studio/lessons/${lessonId}/quiz`, signal);
export const saveQuiz = (lessonId: string, quiz: QuizEdit) =>
  api.put<StudioQuiz>(`/studio/lessons/${lessonId}/quiz`, quiz);

// --- Analytics ------------------------------------------------------------------------------

export const courseAnalytics = (courseId: string, signal?: AbortSignal) =>
  api.get<CourseAnalytics>(`/analytics/courses/${courseId}`, signal);
export const lessonHeatmap = (lessonId: string, signal?: AbortSignal) =>
  api.get<Heatmap>(`/analytics/lessons/${lessonId}/heatmap?buckets=40`, signal);
export const platformOverview = (signal?: AbortSignal) =>
  api.get<Overview>("/analytics/overview", signal);
export const exportUrl = (courseId: string) =>
  `/api/analytics/events.csv${toQueryString({ course_id: courseId })}`;

// --- Administration -----------------------------------------------------------------------

export interface UserQuery {
  q?: string;
  role?: UserRole;
  offset?: number;
  limit?: number;
}

export const listUsers = (query: UserQuery, signal?: AbortSignal) =>
  api.get<Page<AdminUser>>(`/admin/users${toQueryString(query)}`, signal);
export const updateUser = (id: string, changes: { role?: UserRole; is_active?: boolean }) =>
  api.patch<AdminUser>(`/admin/users/${id}`, changes);
