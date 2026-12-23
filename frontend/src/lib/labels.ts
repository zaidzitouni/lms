/** French wording of values that the API sends as English codes. */

import type { CourseStatus, LearnerLevel, LessonKind, UserRole } from "@/api/types";

export const APP_NAME = "Apprendre";

export const ROLE_LABELS: Record<UserRole, string> = {
  learner: "Apprenant",
  instructor: "Formateur",
  admin: "Administrateur",
};

export const LEVEL_LABELS: Record<LearnerLevel, string> = {
  beginner: "Débutant",
  intermediate: "Intermédiaire",
  advanced: "Avancé",
};

const dateFormat = new Intl.DateTimeFormat("fr-FR", { dateStyle: "long" });

/** "13 décembre 2026" */
export function formatDate(iso: string): string {
  return dateFormat.format(new Date(iso));
}

export const KIND_LABELS: Record<LessonKind, string> = {
  video: "Vidéo",
  document: "Document",
  text: "Texte",
  quiz: "Quiz",
};

/** "1 leçon", "3 leçons" (French: 0 and 1 are singular). */
export function plural(count: number, singular: string, pluralForm = `${singular}s`): string {
  return `${count} ${Math.abs(count) < 2 ? singular : pluralForm}`;
}

/** 45 -> "45 min", 60 -> "1 h", 95 -> "1 h 35". */
export function formatMinutes(total: number): string {
  if (total < 60) return `${total} min`;
  const hours = Math.floor(total / 60);
  const minutes = total % 60;
  return minutes === 0 ? `${hours} h` : `${hours} h ${String(minutes).padStart(2, "0")}`;
}

/** Duration of one lesson: measured for videos, estimated otherwise. */
export function lessonMinutes(lesson: {
  duration_seconds: number | null;
  estimated_minutes: number | null;
}): number | null {
  if (lesson.duration_seconds !== null) return Math.max(1, Math.ceil(lesson.duration_seconds / 60));
  return lesson.estimated_minutes;
}

/** 2_202_009 -> "2,1 Mo" */
export function formatBytes(size: number): string {
  const units = ["octets", "Ko", "Mo", "Go"];
  let value = size;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  const text = unit === 0 ? String(value) : value.toFixed(1).replace(".", ",").replace(",0", "");
  return `${text} ${units[unit] ?? ""}`;
}

/** 70 -> "1:10", 3725 -> "1:02:05" (a video position) */
export function formatClock(seconds: number): string {
  const total = Math.floor(seconds);
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const secs = String(total % 60).padStart(2, "0");
  return hours > 0 ? `${hours}:${String(minutes).padStart(2, "0")}:${secs}` : `${minutes}:${secs}`;
}

export const STATUS_LABELS: Record<CourseStatus, string> = {
  draft: "Brouillon",
  published: "Publié",
  archived: "Archivé",
};

/** Options of a level <select>. */
export const LEVEL_OPTIONS = Object.entries(LEVEL_LABELS).map(([value, label]) => ({
  value,
  label,
}));
