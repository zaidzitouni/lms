/**
 * Server data of the studio, analytics and administration screens.
 *
 * Every studio change returns the complete updated course (Part 4). The
 * editor therefore never refetches after a change: `useStudioAction` writes
 * the answer into the cache and every part of the page redraws from it.
 */

import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
  type QueryClient,
} from "@tanstack/react-query";
import { useRef, useState } from "react";

import * as studio from "@/api/studio";
import type { UserQuery } from "@/api/studio";
import type { QuizEdit, StudioCourse, UserRole } from "@/api/types";

export const studioKeys = {
  courses: ["studio", "courses"] as const,
  course: (id: string) => ["studio", "course", id] as const,
  quiz: (lessonId: string) => ["studio", "quiz", lessonId] as const,
  analytics: (courseId: string) => ["analytics", "course", courseId] as const,
  heatmap: (lessonId: string) => ["analytics", "heatmap", lessonId] as const,
  overview: ["analytics", "overview"] as const,
  users: (query: UserQuery) => ["admin", "users", query] as const,
};

export function useStudioCourses() {
  return useQuery({
    queryKey: studioKeys.courses,
    queryFn: ({ signal }) => studio.listStudioCourses(signal),
  });
}

export function useStudioCourse(id: string) {
  return useQuery({
    queryKey: studioKeys.course(id),
    queryFn: ({ signal }) => studio.getStudioCourse(id, signal),
  });
}

/** A changed course also changes the list, and what learners see. */
function storeCourse(client: QueryClient, course: StudioCourse) {
  client.setQueryData(studioKeys.course(course.id), course);
  void client.invalidateQueries({ queryKey: studioKeys.courses });
  void client.invalidateQueries({ queryKey: ["course"] });
  void client.invalidateQueries({ queryKey: ["catalogue"] });
}

/**
 * Run any studio change that answers with the course: add a module, rename a
 * lesson, publish... One mutation per editor, so the page shows one place
 * for "what just failed".
 */
export function useStudioAction() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (action: () => Promise<StudioCourse>) => action(),
    onSuccess: (course) => {
      storeCourse(client, course);
    },
  });
}

export function useCreateCourse() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: studio.createCourse,
    onSuccess: (course) => {
      storeCourse(client, course);
    },
  });
}

export function useDeleteCourse() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: studio.deleteCourse,
    onSuccess: () => client.invalidateQueries({ queryKey: studioKeys.courses }),
  });
}

export type UploadPhase = "idle" | "preparing" | "sending" | "verifying" | "done" | "error";

/**
 * The three steps of a file upload (Part 4), with progress for the second:
 * ask the API for a signed form, send the file straight to storage, ask the
 * API to verify it. The verified course comes back and refreshes the editor.
 */
export function useUpload(lessonId: string) {
  const client = useQueryClient();
  const [phase, setPhase] = useState<UploadPhase>("idle");
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const controller = useRef<AbortController | null>(null);

  async function start(file: File) {
    controller.current = new AbortController();
    setError(null);
    setProgress(0);
    try {
      setPhase("preparing");
      const ticket = await studio.requestUpload(lessonId, file);
      setPhase("sending");
      await studio.uploadToStorage(ticket, file, setProgress, controller.current.signal);
      setPhase("verifying");
      const course = await studio.completeUpload(ticket.asset_id);
      storeCourse(client, course);
      setPhase("done");
    } catch (caught) {
      if (caught instanceof DOMException && caught.name === "AbortError") {
        setPhase("idle");
        return;
      }
      setError(caught instanceof Error ? caught.message : studio.UPLOAD_FAILED);
      setPhase("error");
    }
  }

  return {
    phase,
    progress,
    error,
    start: (file: File) => void start(file),
    cancel: () => controller.current?.abort(),
  };
}

export function useStudioQuiz(lessonId: string) {
  return useQuery({
    queryKey: studioKeys.quiz(lessonId),
    queryFn: ({ signal }) => studio.getStudioQuiz(lessonId, signal),
  });
}

export function useSaveQuiz(lessonId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (quiz: QuizEdit) => studio.saveQuiz(lessonId, quiz),
    onSuccess: (saved) => {
      client.setQueryData(studioKeys.quiz(lessonId), saved);
    },
  });
}

// --- Analytics and administration --------------------------------------------------

export function useCourseAnalytics(courseId: string) {
  return useQuery({
    queryKey: studioKeys.analytics(courseId),
    queryFn: ({ signal }) => studio.courseAnalytics(courseId, signal),
  });
}

export function useHeatmap(lessonId: string | null) {
  return useQuery({
    queryKey: studioKeys.heatmap(lessonId ?? ""),
    queryFn: ({ signal }) => studio.lessonHeatmap(lessonId ?? "", signal),
    enabled: lessonId !== null,
  });
}

export function useOverview() {
  return useQuery({
    queryKey: studioKeys.overview,
    queryFn: ({ signal }) => studio.platformOverview(signal),
  });
}

export function useUsers(query: UserQuery) {
  return useQuery({
    queryKey: studioKeys.users(query),
    queryFn: ({ signal }) => studio.listUsers(query, signal),
    placeholderData: keepPreviousData,
  });
}

export function useUpdateUser() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ...changes }: { id: string; role?: UserRole; is_active?: boolean }) =>
      studio.updateUser(id, changes),
    onSuccess: () => client.invalidateQueries({ queryKey: ["admin", "users"] }),
  });
}
