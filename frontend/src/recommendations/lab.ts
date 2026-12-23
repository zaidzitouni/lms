/** Pure helpers of the algorithm lab (no React), unit-tested in `lab.test.ts`. */

import type { AlgorithmInfo, HistoryRelation, ModelState, ParameterValue } from "@/api/types";

export type Parameters = Record<string, ParameterValue>;

/** Every parameter at its declared default. */
export function defaultParameters(algorithm: AlgorithmInfo): Parameters {
  return Object.fromEntries(
    Object.entries(algorithm.parameters).map(([name, spec]) => [name, spec.default]),
  );
}

/** Defaults, overridden by the saved values that this algorithm still declares. */
export function withSaved(algorithm: AlgorithmInfo, saved: Parameters): Parameters {
  const result = defaultParameters(algorithm);
  for (const [name, value] of Object.entries(saved)) {
    if (name in result) result[name] = value;
  }
  return result;
}

/** Only the values that differ from the defaults (what is worth showing). */
export function changedParameters(algorithm: AlgorithmInfo, values: Parameters): Parameters {
  return Object.fromEntries(
    Object.entries(values).filter(([name, value]) => algorithm.parameters[name]?.default !== value),
  );
}

/** "python, données ,, Réseaux" -> ["python", "données", "Réseaux"] (no duplicates). */
export function parseInterests(text: string): string[] {
  const seen = new Set<string>();
  const result: string[] = [];
  for (const raw of text.split(",")) {
    const value = raw.trim().replace(/\s+/g, " ");
    const key = value.toLocaleLowerCase("fr");
    if (value && !seen.has(key)) {
      seen.add(key);
      result.push(value);
    }
  }
  return result;
}

export const RELATION_LABELS: Record<HistoryRelation, string> = {
  enrolled: "Suivi",
  completed: "Terminé",
  favorite: "Favori",
};

export const MODEL_STATE_LABELS: Record<ModelState, string> = {
  not_installed: "Non installé",
  not_prepared: "Installé, non préparé",
  loading: "Préparation en cours…",
  ready: "Prêt",
  error: "Erreur",
};

/** Labels of the numbers an algorithm attaches to each recommendation. */
export const DETAIL_LABELS: Record<string, string> = {
  // Cosines for TF-IDF, LSA and embeddings; raw BM25 points for BM25.
  interest_similarity: "Part de l’intérêt le plus proche",
  history_similarity: "Part du cours suivi le plus proche",
  mmr: "Score MMR au moment du choix",
  lexical: "Score lexical (TF-IDF)",
  semantic: "Score sémantique (embeddings)",
  recent_enrolments: "Inscriptions récentes",
  answers: "Nombre d’avis",
};

/** 0.123456 -> "0,123"; integers stay integers. */
export function formatScore(value: number): string {
  if (Number.isInteger(value)) return String(value);
  return value.toLocaleString("fr-FR", { maximumFractionDigits: 3, minimumFractionDigits: 3 });
}
