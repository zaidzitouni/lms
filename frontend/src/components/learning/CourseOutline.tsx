import { Link } from "react-router";

import type { ModuleOutline } from "@/api/types";
import { formatMinutes, KIND_LABELS, lessonMinutes } from "@/lib/labels";

import styles from "./CourseOutline.module.css";

interface CourseOutlineProps {
  modules: ModuleOutline[];
  /** Whether lessons can be opened (enrolled learner or author). */
  linkable: boolean;
  /** Highlighted lesson (on the lesson page). */
  currentLessonId?: string;
  compact?: boolean;
}

/** Modules and lessons in teaching order, with completion marks. */
export function CourseOutline({ modules, linkable, currentLessonId, compact }: CourseOutlineProps) {
  return (
    <ol className={`${styles.modules} ${compact ? styles.compact : ""}`}>
      {modules.map((module) => (
        <li key={module.id}>
          <h3 className={styles.moduleTitle}>
            <span className={styles.number}>Module {module.position}</span> {module.title}
          </h3>
          {!compact && module.description && (
            <p className={styles.description}>{module.description}</p>
          )}
          <ol className={styles.lessons}>
            {module.lessons.map((lesson) => {
              const minutes = lessonMinutes(lesson);
              const current = lesson.id === currentLessonId;
              const status =
                lesson.completed === true ? (
                  <span className={styles.done} title="Terminée">
                    ✓<span className="visually-hidden"> (terminée)</span>
                  </span>
                ) : (
                  <span className={styles.todo} aria-hidden="true" />
                );
              const title = linkable ? (
                <Link
                  to={`/lecons/${lesson.id}`}
                  className={styles.lessonLink}
                  aria-current={current ? "page" : undefined}
                >
                  {lesson.title}
                </Link>
              ) : (
                <span>{lesson.title}</span>
              );
              return (
                <li key={lesson.id} className={current ? styles.current : undefined}>
                  {lesson.completed !== null && status}
                  <span className={styles.lessonTitle}>{title}</span>
                  {!compact && (
                    <span className={styles.meta}>
                      {KIND_LABELS[lesson.kind]}
                      {minutes !== null && ` · ${formatMinutes(minutes)}`}
                    </span>
                  )}
                </li>
              );
            })}
          </ol>
        </li>
      ))}
    </ol>
  );
}
