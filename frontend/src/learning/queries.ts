/**
 * Server data of the learner side, as TanStack Query hooks.
 *
 * Every cache key is built here, so the rules "what must be refreshed after
 * which change" live in one file instead of being scattered across pages.
 */

import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
  type QueryClient,
} from "@tanstack/react-query";

import * as learning from "@/api/learning";
import type { CatalogueQuery } from "@/api/learning";
import type { CourseDetail, LessonDetail } from "@/api/types";

export const keys = {
  catalogue: (query: CatalogueQuery) => ["catalogue", query] as const,
  topics: ["topics"] as const,
  course: (slug: string) => ["course", slug] as const,
  myCourses: ["my-courses"] as const,
  lesson: (id: string) => ["lesson", id] as const,
  media: (lessonId: string) => ["media", lessonId] as const,
};

export function useCatalogue(query: CatalogueQuery) {
  return useQuery({
    queryKey: keys.catalogue(query),
    queryFn: ({ signal }) => learning.listCourses(query, signal),
    // While the next page or filter loads, keep showing the current results
    // (dimmed) instead of flashing an empty list.
    placeholderData: keepPreviousData,
  });
}

export function useTopics() {
  return useQuery({
    queryKey: keys.topics,
    queryFn: ({ signal }) => learning.listTopics(signal),
    staleTime: 10 * 60_000,
  });
}

export function useCourse(slug: string) {
  return useQuery({
    queryKey: keys.course(slug),
    queryFn: ({ signal }) => learning.getCourse(slug, signal),
  });
}

export function useMyCourses() {
  return useQuery({
    queryKey: keys.myCourses,
    queryFn: ({ signal }) => learning.myCourses(signal),
  });
}

export function useLesson(lessonId: string) {
  return useQuery({
    queryKey: keys.lesson(lessonId),
    queryFn: ({ signal }) => learning.getLesson(lessonId, signal),
  });
}

/**
 * The signed address of a lesson's file.
 *
 * It must *not* be refreshed in the background: a new address for a playing
 * video would restart it. It is fetched once and renewed only when the
 * player reports that the old one stopped working (see VideoPlayer).
 */
export function useMediaLink(lessonId: string, enabled: boolean) {
  return useQuery({
    queryKey: keys.media(lessonId),
    queryFn: ({ signal }) => learning.getMediaLink(lessonId, signal),
    enabled,
    staleTime: Infinity,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
    gcTime: 60_000,
  });
}

/** Enrolment changes the course page, the catalogue flags and "my courses". */
function refreshAfterEnrollment(client: QueryClient, slug: string) {
  return Promise.all([
    client.invalidateQueries({ queryKey: keys.course(slug) }),
    client.invalidateQueries({ queryKey: ["catalogue"] }),
    client.invalidateQueries({ queryKey: keys.myCourses }),
  ]);
}

export function useEnrollment(course: Pick<CourseDetail, "id" | "slug">) {
  const client = useQueryClient();
  const enroll = useMutation({
    mutationFn: () => learning.enroll(course.id),
    onSuccess: () => refreshAfterEnrollment(client, course.slug),
  });
  const leave = useMutation({
    mutationFn: () => learning.unenroll(course.id),
    onSuccess: () => refreshAfterEnrollment(client, course.slug),
  });
  return { enroll, leave };
}

/**
 * Tick or untick a lesson. The lesson page updates *immediately* (an
 * "optimistic update"), then the course outline and "my courses" are
 * refreshed with the server's figures. If the request fails, the tick is
 * put back as it was.
 */
export function useLessonCompletion(lesson: Pick<LessonDetail, "id" | "course">) {
  const client = useQueryClient();
  const lessonKey = keys.lesson(lesson.id);
  return useMutation({
    mutationFn: (completed: boolean) => learning.setLessonCompleted(lesson.id, completed),
    onMutate: async (completed) => {
      await client.cancelQueries({ queryKey: lessonKey });
      const before = client.getQueryData<LessonDetail>(lessonKey);
      if (before) client.setQueryData<LessonDetail>(lessonKey, { ...before, completed });
      return { before };
    },
    onError: (_error, _completed, context) => {
      if (context?.before) client.setQueryData(lessonKey, context.before);
    },
    onSettled: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: keys.course(lesson.course.slug) }),
        client.invalidateQueries({ queryKey: keys.myCourses }),
      ]),
  });
}
