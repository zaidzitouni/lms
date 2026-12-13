import type { CourseProgress } from "@/api/types";
import { plural } from "@/lib/labels";

import styles from "./ProgressBar.module.css";

/**
 * Course progress as a bar and in words. The native <progress> element is
 * announced by screen readers with its value; the sentence below repeats it
 * for everyone.
 */
export function ProgressBar({ progress, label }: { progress: CourseProgress; label: string }) {
  const done = progress.percent === 100;
  return (
    <div className={styles.wrapper}>
      <progress
        className={`${styles.bar} ${done ? styles.done : ""}`}
        max={100}
        value={progress.percent}
        aria-label={label}
      />
      <p className={styles.caption}>
        {progress.percent} % ·{" "}
        {plural(progress.completed_lessons, "leçon terminée", "leçons terminées")} sur{" "}
        {progress.total_lessons}
      </p>
    </div>
  );
}
