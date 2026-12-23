/** Realistic API answers for the learner pages. */

import type {
  CourseDetail,
  CourseSummary,
  LessonDetail,
  LessonOutline,
  MediaLink,
  MyCourse,
  Page,
} from "@/api/types";

export function summary(overrides: Partial<CourseSummary> = {}): CourseSummary {
  return {
    id: "c-python",
    slug: "les-bases-de-python",
    title: "Les bases de Python",
    summary: "Variables, conditions, boucles et fonctions.",
    topic: "Programmation",
    level: "beginner",
    tags: ["python"],
    status: "published",
    owner: { id: "u-claire", display_name: "Claire Dubois" },
    module_count: 1,
    lesson_count: 3,
    total_minutes: 95,
    published_at: "2026-12-01T10:00:00Z",
    enrolled: null,
    favorite: null,
    ...overrides,
  };
}

export function page<T>(items: T[], total = items.length): Page<T> {
  return { items, total, offset: 0, limit: 12 };
}

const outline = (
  id: string,
  title: string,
  kind: LessonOutline["kind"],
  position: number,
  completed: boolean | null,
): LessonOutline => ({
  id,
  title,
  kind,
  position,
  duration_seconds: kind === "video" ? 754 : null,
  estimated_minutes: kind === "video" ? null : 10,
  completed,
});

/** A course of three lessons; `done` lists completed lesson ids (enrolled only). */
export function detail(
  options: { enrolled?: boolean | null; done?: string[]; canEdit?: boolean } = {},
): CourseDetail {
  const enrolled = options.enrolled ?? null;
  const done = options.done ?? [];
  const mark = (id: string) => (enrolled ? done.includes(id) : null);
  return {
    ...summary({ enrolled }),
    description: "Un premier contact **progressif** avec Python.",
    can_edit: options.canEdit ?? false,
    modules: [
      {
        id: "m1",
        title: "Premiers pas",
        description: "",
        position: 1,
        lessons: [
          outline("l1", "Installer Python", "text", 1, mark("l1")),
          outline("l2", "Démonstration", "video", 2, mark("l2")),
          outline("l3", "Aide-mémoire", "document", 3, mark("l3")),
        ],
      },
    ],
    progress: enrolled
      ? {
          completed_lessons: done.length,
          total_lessons: 3,
          percent: Math.floor((done.length * 100) / 3),
          completed_at: done.length === 3 ? "2026-12-10T10:00:00Z" : null,
        }
      : null,
  };
}

export function lesson(overrides: Partial<LessonDetail> = {}): LessonDetail {
  return {
    id: "l1",
    title: "Installer Python",
    kind: "text",
    body: '## Objectif\n\nExécuter `print("Bonjour")`.\n\n<script>window.hacked = true</script>',
    duration_seconds: null,
    estimated_minutes: 10,
    course: { id: "c-python", slug: "les-bases-de-python", title: "Les bases de Python" },
    module: { id: "m1", title: "Premiers pas" },
    previous_lesson_id: null,
    next_lesson_id: "l2",
    completed: false,
    media: null,
    watched_percent: null,
    resume_position_seconds: null,
    feedback: null,
    quiz: null,
    ...overrides,
  };
}

export const VIDEO_MEDIA = {
  id: "a1",
  content_type: "video/mp4",
  original_filename: "demo.mp4",
  size_bytes: 2_202_009,
  duration_seconds: 754,
  verified_at: "2026-12-01T10:00:00Z",
};

export function mediaLink(url: string): MediaLink {
  return {
    url,
    expires_at: "2026-12-13T14:00:00Z",
    content_type: "video/mp4",
    filename: "demo.mp4",
    size_bytes: 2_202_009,
  };
}

export function myCourse(percent: number, overrides: Partial<CourseSummary> = {}): MyCourse {
  return {
    course: summary({ enrolled: true, ...overrides }),
    enrolled_at: "2026-12-05T10:00:00Z",
    progress: {
      completed_lessons: Math.round((percent / 100) * 3),
      total_lessons: 3,
      percent,
      completed_at: percent === 100 ? "2026-12-10T10:00:00Z" : null,
    },
  };
}
