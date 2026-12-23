import { useState } from "react";

import type { CourseSummary, HistoryRelation, PreviewRequest } from "@/api/types";
import { RELATION_LABELS } from "@/recommendations/lab";

import styles from "./Lab.module.css";

export type ComposedHistory = PreviewRequest["history"];

const RELATIONS = Object.entries(RELATION_LABELS) as [HistoryRelation, string][];

/**
 * A made-up learner: interests typed as text, and past courses picked from
 * the catalogue. The lab never loads a real learner's history.
 */
export function ProfileComposer({
  courses,
  interests,
  onInterests,
  history,
  onHistory,
}: {
  courses: CourseSummary[];
  interests: string;
  onInterests: (text: string) => void;
  history: ComposedHistory;
  onHistory: (history: ComposedHistory) => void;
}) {
  const [courseId, setCourseId] = useState("");
  const [relation, setRelation] = useState<HistoryRelation>("enrolled");
  const titles = new Map(courses.map((course) => [course.id, course.title]));
  const available = courses.filter((course) => !history.some((h) => h.course_id === course.id));

  return (
    <fieldset className={styles.fieldset}>
      <legend>Profil de l’apprenant fictif</legend>
      <label htmlFor="lab-interests" className={styles.label}>
        Centres d’intérêt
      </label>
      <input
        id="lab-interests"
        type="text"
        className={styles.wide}
        placeholder="python, réseaux, intelligence artificielle"
        aria-describedby="lab-interests-help"
        value={interests}
        onChange={(event) => {
          onInterests(event.target.value);
        }}
      />
      <p id="lab-interests-help" className={styles.help}>
        Séparés par des virgules, comme dans « Mon compte ».
      </p>

      <p className={styles.label} id="lab-history">
        Historique
      </p>
      {history.length === 0 ? (
        <p className={styles.muted}>Aucun cours : l’apprenant débute.</p>
      ) : (
        <ul className={styles.history} aria-labelledby="lab-history">
          {history.map((entry) => (
            <li key={entry.course_id}>
              <span>
                {titles.get(entry.course_id) ?? "Cours retiré"} ·{" "}
                <strong>{RELATION_LABELS[entry.relation]}</strong>
              </span>
              <button
                type="button"
                className={styles.small}
                onClick={() => {
                  onHistory(history.filter((h) => h.course_id !== entry.course_id));
                }}
              >
                Retirer<span className="visually-hidden"> {titles.get(entry.course_id)}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      <div className={styles.inline}>
        <label htmlFor="lab-course" className="visually-hidden">
          Cours à ajouter à l’historique
        </label>
        <select
          id="lab-course"
          value={courseId}
          onChange={(event) => {
            setCourseId(event.target.value);
          }}
        >
          <option value="">Choisir un cours…</option>
          {available.map((course) => (
            <option key={course.id} value={course.id}>
              {course.title}
            </option>
          ))}
        </select>
        <label htmlFor="lab-relation" className="visually-hidden">
          Relation au cours
        </label>
        <select
          id="lab-relation"
          value={relation}
          onChange={(event) => {
            setRelation(event.target.value as HistoryRelation);
          }}
        >
          {RELATIONS.map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
        <button
          type="button"
          className={styles.small}
          disabled={!courseId}
          onClick={() => {
            onHistory([...history, { course_id: courseId, relation }]);
            setCourseId("");
          }}
        >
          Ajouter à l’historique
        </button>
      </div>
    </fieldset>
  );
}
