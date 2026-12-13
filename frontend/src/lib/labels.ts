/** French wording of values that the API sends as English codes. */

import type { LearnerLevel, UserRole } from "@/api/types";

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
