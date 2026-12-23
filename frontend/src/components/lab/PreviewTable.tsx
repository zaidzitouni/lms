import { Link } from "react-router";

import type { PreviewResult } from "@/api/types";
import { Alert } from "@/components/ui/Alert";
import { DETAIL_LABELS, formatScore } from "@/recommendations/lab";

import styles from "./Lab.module.css";

/** The ranking, with every number the algorithm produced. */
export function PreviewTable({
  result,
  names,
}: {
  result: PreviewResult;
  names: Map<string, string>;
}) {
  const replaced = result.effective_algorithm !== result.algorithm;
  return (
    <section aria-labelledby="lab-results" className={styles.results}>
      <h3 id="lab-results">Résultat</h3>
      {replaced && result.fallback && (
        <Alert
          tone="info"
          title={`Repli sur « ${names.get(result.effective_algorithm) ?? result.effective_algorithm} »`}
        >
          <p>{result.fallback}</p>
        </Alert>
      )}
      <p className={styles.muted} role="status">
        {result.entries.length} cours sur {result.candidate_count} candidats (
        {result.catalogue_size} publiés) · calculé en {formatScore(result.elapsed_ms)} ms
        {typeof result.metadata.components === "number" &&
          ` · ${String(result.metadata.components)} dimensions latentes`}
        {typeof result.metadata.model === "string" && ` · modèle ${result.metadata.model}`}
      </p>
      {result.entries.length === 0 ? (
        <p>Aucun cours à recommander pour ce profil.</p>
      ) : (
        <div className={styles.tableWrap}>
          <table className={styles.table}>
            <thead>
              <tr>
                <th scope="col" className={styles.number}>
                  Rang
                </th>
                <th scope="col">Cours</th>
                <th scope="col" className={styles.number}>
                  Score
                </th>
                <th scope="col">Raison affichée</th>
                <th scope="col">Détails</th>
              </tr>
            </thead>
            <tbody>
              {result.entries.map((entry, index) => (
                <tr key={entry.course_id} className={entry.filled ? styles.filled : undefined}>
                  <td className={styles.number}>{index + 1}</td>
                  <td>
                    <Link to={`/cours/${entry.slug}`}>{entry.title}</Link>
                    <span className={styles.muted}> · {entry.topic}</span>
                    {entry.filled && <span className={styles.tag}>complément</span>}
                  </td>
                  <td className={styles.number}>{formatScore(entry.score)}</td>
                  <td>{entry.reason}</td>
                  <td>
                    {Object.keys(entry.details).length > 0 && (
                      <dl className={styles.details}>
                        {Object.entries(entry.details).map(([name, value]) => (
                          <div key={name}>
                            <dt>{DETAIL_LABELS[name] ?? name}</dt>
                            <dd>{formatScore(value)}</dd>
                          </div>
                        ))}
                      </dl>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {result.entries.some((entry) => entry.filled) && (
        <p className={styles.help}>
          « complément » : cours ajoutés par popularité pour atteindre K. Les scores de ces lignes
          sont des nombres d’apprenants, pas des similarités.
        </p>
      )}
    </section>
  );
}
