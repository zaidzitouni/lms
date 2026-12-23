import { Link } from "react-router";

import { ActivityChart } from "@/components/studio/Charts";
import { Tiles } from "@/components/studio/Tiles";
import { Alert } from "@/components/ui/Alert";
import { Loading } from "@/components/ui/Loading";
import { usePageTitle } from "@/lib/usePageTitle";
import { useOverview } from "@/studio/queries";

import styles from "../studio/Studio.module.css";

/** Platform-wide figures for administrators. */
export function AdminDashboardPage() {
  usePageTitle("Administration");
  const overview = useOverview();

  return (
    <>
      <div className={styles.header}>
        <div>
          <h1>Administration</h1>
          <p className={styles.links}>
            <Link to="/admin/utilisateurs">Gérer les utilisateurs</Link>
            <Link to="/admin/algorithmes">Algorithmes de recommandation</Link>
            <Link to="/studio">Tous les cours (studio)</Link>
          </p>
        </div>
      </div>

      {overview.isPending ? (
        <Loading />
      ) : overview.isError ? (
        <Alert tone="error">
          <p>{overview.error.message}</p>
        </Alert>
      ) : (
        <>
          <Tiles
            items={[
              { label: "Comptes", value: String(overview.data.users) },
              { label: "Cours publiés", value: String(overview.data.published_courses) },
              { label: "Inscriptions", value: String(overview.data.enrollments) },
              { label: "Cours terminés", value: String(overview.data.completed_enrollments) },
              { label: "Actifs sur 7 jours", value: String(overview.data.active_users_7_days) },
            ]}
          />

          <section className={styles.panel} aria-labelledby="activity">
            <h2 id="activity">Activité quotidienne</h2>
            {overview.data.daily_activity.length === 0 ? (
              <p>Aucune activité enregistrée sur la période.</p>
            ) : (
              <ActivityChart days={overview.data.daily_activity} />
            )}
          </section>

          <section className={styles.panel} aria-labelledby="searches">
            <h2 id="searches">Recherches les plus fréquentes</h2>
            <p className={styles.muted}>
              Une recherche souvent sans résultat révèle un sujet que le catalogue ne couvre pas
              encore.
            </p>
            {overview.data.top_searches.length === 0 ? (
              <p>Aucune recherche sur la période.</p>
            ) : (
              <table className={styles.table}>
                <thead>
                  <tr>
                    <th scope="col">Recherche</th>
                    <th scope="col" className={styles.number}>
                      Nombre
                    </th>
                    <th scope="col" className={styles.number}>
                      Sans résultat
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {overview.data.top_searches.map((search) => (
                    <tr key={search.query}>
                      <td>
                        {search.query}
                        {search.without_results === search.count && (
                          <span className={styles.warning}> · jamais de résultat</span>
                        )}
                      </td>
                      <td className={styles.number}>{search.count}</td>
                      <td className={styles.number}>{search.without_results}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>
        </>
      )}
    </>
  );
}
