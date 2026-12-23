import type { CourseStatus } from "@/api/types";
import { STATUS_LABELS } from "@/lib/labels";

import styles from "@/pages/studio/Studio.module.css";

export function StatusBadge({ status }: { status: CourseStatus }) {
  return <span className={`${styles.badge} ${styles[status]}`}>{STATUS_LABELS[status]}</span>;
}
