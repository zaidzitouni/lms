import type { CourseDetail, LessonOutline } from "@/api/types";

/** Every lesson of a course, in teaching order. */
export function allLessons(course: Pick<CourseDetail, "modules">): LessonOutline[] {
  return course.modules.flatMap((module) => module.lessons);
}

/** The lesson to open with "Commencer" / "Continuer": the first one not done. */
export function nextLessonId(course: Pick<CourseDetail, "modules">): string | null {
  const lessons = allLessons(course);
  return (lessons.find((lesson) => lesson.completed !== true) ?? lessons[0])?.id ?? null;
}
