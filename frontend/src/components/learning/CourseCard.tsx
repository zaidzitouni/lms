import type { ReactNode } from "react";
import { Link } from "react-router";

import type { CourseSummary } from "@/api/types";
import { formatMinutes, LEVEL_LABELS, plural } from "@/lib/labels";

import styles from "./CourseCard.module.css";

/** Topic · level · duration · lessons, shared by cards and the course page. */
export function CourseFacts({ course }: { course: CourseSummary }) {
  return (
    <ul className={styles.facts} aria-label="Caractéristiques du cours">
      <li>{course.topic}</li>
      <li>{LEVEL_LABELS[course.level]}</li>
      <li>{formatMinutes(course.total_minutes)}</li>
      <li>{plural(course.lesson_count, "leçon")}</li>
    </ul>
  );
}

/**
 * One course in a list. The whole card is clickable, but only the title is
 * a link: screen readers then announce one clear link per card instead of a
 * long one made of every text in the card.
 */
export function CourseCard({
  course,
  footer,
  heading = "h2",
  onOpen,
}: {
  course: CourseSummary;
  footer?: ReactNode;
  /** `h3` when the cards sit under a section heading (`h2`). */
  heading?: "h2" | "h3";
  /** Called when the learner opens the course from this card. */
  onOpen?: () => void;
}) {
  const Heading = heading;
  return (
    <article className={styles.card}>
      <Heading className={`${styles.title} ${course.enrolled ? styles.withBadge : ""}`}>
        <Link to={`/cours/${course.slug}`} className={styles.link} onClick={onOpen}>
          {course.title}
        </Link>
      </Heading>
      {course.enrolled && <span className={styles.badge}>Inscrit</span>}
      <p className={styles.summary}>{course.summary}</p>
      <CourseFacts course={course} />
      <p className={styles.owner}>Par {course.owner.display_name}</p>
      {footer && <div className={styles.footer}>{footer}</div>}
    </article>
  );
}
