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
import { ApiError } from "@/api/client";
import type { CourseDetail, LessonDetail, WatchReport } from "@/api/types";
import { recommendationKeys } from "@/recommendations/queries";

export const keys = {
  catalogue: (query: CatalogueQuery) => ["catalogue", query] as const,
  topics: ["topics"] as const,
  course: (slug: string) => ["course", slug] as const,
  myCourses: ["my-courses"] as const,
  lesson: (id: string) => ["lesson", id] as const,
  media: (lessonId: string) => ["media", lessonId] as const,
  favorites: ["favorites"] as const,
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

/**
 * Enrolment changes the course page, the catalogue flags, "my courses", and
 * the recommendations (an enrolled course is no longer recommended).
 */
function refreshAfterEnrollment(client: QueryClient, slug: string) {
  return Promise.all([
    client.invalidateQueries({ queryKey: keys.course(slug) }),
    client.invalidateQueries({ queryKey: ["catalogue"] }),
    client.invalidateQueries({ queryKey: keys.myCourses }),
    client.invalidateQueries({ queryKey: recommendationKeys.all }),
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

export function useMyFavorites() {
  return useQuery({
    queryKey: keys.favorites,
    queryFn: ({ signal }) => learning.myFavorites(signal),
  });
}

/** Bookmark a course. The star changes at once; the lists refresh after. */
export function useFavorite(course: Pick<CourseDetail, "id" | "slug">) {
  const client = useQueryClient();
  const courseKey = keys.course(course.slug);
  return useMutation({
    mutationFn: (favorite: boolean) => learning.setFavorite(course.id, favorite),
    onMutate: async (favorite) => {
      await client.cancelQueries({ queryKey: courseKey });
      const before = client.getQueryData<CourseDetail>(courseKey);
      if (before) client.setQueryData<CourseDetail>(courseKey, { ...before, favorite });
      return { before };
    },
    onError: (_error, _favorite, context) => {
      if (context?.before) client.setQueryData(courseKey, context.before);
    },
    onSettled: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: courseKey }),
        client.invalidateQueries({ queryKey: keys.favorites }),
        client.invalidateQueries({ queryKey: ["catalogue"] }),
        client.invalidateQueries({ queryKey: keys.myCourses }),
        client.invalidateQueries({ queryKey: recommendationKeys.all }),
      ]),
  });
}

/** "Was this lesson useful?" Answering again with the same value withdraws it. */
export function useLessonFeedback(lessonId: string) {
  const client = useQueryClient();
  const lessonKey = keys.lesson(lessonId);
  return useMutation({
    mutationFn: (useful: boolean | null) => learning.setFeedback(lessonId, useful),
    onMutate: async (useful) => {
      await client.cancelQueries({ queryKey: lessonKey });
      const before = client.getQueryData<LessonDetail>(lessonKey);
      if (before) client.setQueryData<LessonDetail>(lessonKey, { ...before, feedback: useful });
      return { before };
    },
    onError: (_error, _useful, context) => {
      if (context?.before) client.setQueryData(lessonKey, context.before);
    },
  });
}

/**
 * The function the video player calls to send a report.
 *
 * - A network failure is re-thrown, so the tracker keeps the segments and
 *   sends them with the next report.
 * - A refusal (4xx) is final: resending the same report would be refused
 *   again, so it is dropped.
 * - When a report completes the lesson (enough of the video watched), the
 *   page shows it at once and the plan and "my courses" refresh.
 */
export function useWatchReporter(lesson: Pick<LessonDetail, "id" | "course">) {
  const client = useQueryClient();
  return async (report: WatchReport, keepalive: boolean): Promise<void> => {
    let state;
    try {
      state = await learning.reportWatch(lesson.id, report, keepalive);
    } catch (error) {
      if (error instanceof ApiError && error.status >= 400 && error.status < 500) return;
      throw error;
    }
    const cached = client.getQueryData<LessonDetail>(keys.lesson(lesson.id));
    if (cached) {
      client.setQueryData<LessonDetail>(keys.lesson(lesson.id), {
        ...cached,
        watched_percent: state.watched_percent,
        completed: state.completed,
      });
    }
    if (state.course_progress) {
      await Promise.all([
        client.invalidateQueries({ queryKey: keys.course(lesson.course.slug) }),
        client.invalidateQueries({ queryKey: keys.myCourses }),
      ]);
    }
  };
}

/**
 * Submit a quiz. The lesson in the cache takes the new attempt count and
 * best score at once; passing completes the lesson, so the course outline
 * and "my courses" refresh too.
 */
export function useSubmitQuiz(lesson: Pick<LessonDetail, "id" | "course">) {
  const client = useQueryClient();
  const lessonKey = keys.lesson(lesson.id);
  return useMutation({
    mutationFn: (answers: { question_id: string; option_ids: string[] }[]) =>
      learning.submitQuiz(lesson.id, answers),
    onSuccess: (result) => {
      if (!result.recorded) return;
      const before = client.getQueryData<LessonDetail>(lessonKey);
      if (before?.quiz) {
        client.setQueryData<LessonDetail>(lessonKey, {
          ...before,
          completed: result.passed ? true : before.completed,
          quiz: {
            ...before.quiz,
            attempts: result.attempts,
            best_percent: result.best_percent,
            passed: before.quiz.passed || result.passed,
          },
        });
      }
      return Promise.all([
        client.invalidateQueries({ queryKey: keys.course(lesson.course.slug) }),
        client.invalidateQueries({ queryKey: keys.myCourses }),
      ]);
    },
  });
}
