import { useState } from "react";
import { Link, useParams } from "react-router";

import { ApiError } from "@/api/client";
import { exportUrl } from "@/api/studio";
import type { CourseAnalytics, LessonStats } from "@/api/types";
import { HeatmapChart } from "@/components/studio/Charts";
import { Tiles } from "@/components/studio/Tiles";
import { Alert } from "@/components/ui/Alert";
import { SelectField } from "@/components/ui/Field";
import { Loading } from "@/components/ui/Loading";
import { KIND_LABELS } from "@/lib/labels";
import { usePageTitle } from "@/lib/usePageTitle";
import { useCourseAnalytics, useHeatmap } from "@/studio/queries";

import { NotFoundPage } from "../ErrorPages";
import styles from "./Studio.module.css";

export function CourseStatsPage() {
  const { courseId = "" } = useParams();
  const analytics = useCourseAnalytics(courseId);
  usePageTitle(analytics.data ? `Statistiques · ${analytics.data.title}` : "Statistiques");

  if (analytics.isPending) return <Loading />;
  if (analytics.isError) {
    if (analytics.error instanceof ApiError && analytics.error.status === 404)
      return <NotFoundPage />;
    return (
      <Alert tone="error">
        <p>{analytics.error.message}</p>
      </Alert>
    );
  }
  return <Stats courseId={courseId} data={analytics.data} />;
}

function Stats({ courseId, data }: { courseId: string; data: CourseAnalytics }) {
  const videos = data.lessons.filter((lesson) => lesson.kind === "video");
  const [videoId, setVideoId] = useState<string | null>(videos[0]?.id ?? null);

  return (
    <>
      <div className={styles.header}>
        <div>
          <p className={styles.breadcrumb}>
            <Link to="/studio">Studio</Link> <span aria-hidden="true">›</span>{" "}
            <Link to={`/studio/cours/${courseId}`}>{data.title}</Link>
          </p>
          <h1>Statistiques</h1>
        </div>
        {/* A plain link: the browser downloads the CSV with the session cookie. */}
        <a href={exportUrl(courseId)} download>
          Exporter les événements (CSV, pseudonymisé)
        </a>
      </div>

      <Tiles
        items={[
          { label: "Inscrits", value: String(data.enrolled) },
          {
            label: "Cours terminés",
            value: `${String(data.completed)} (${String(data.completion_rate)} %)`,
          },
          { label: "Progression moyenne", value: `${String(data.average_progress)} %` },
          { label: "Actifs sur 7 jours", value: String(data.active_learners_7_days) },
          { label: "Actifs sur 30 jours", value: String(data.active_learners_30_days) },
          { label: "Favoris", value: String(data.favorites) },
        ]}
      />

      <section className={styles.panel} aria-labelledby="lessons-stats">
        <h2 id="lessons-stats">Leçon par leçon</h2>
        <p className={styles.muted}>
          Une chute brutale du taux de complétion d’une leçon à la suivante signale souvent
          l’endroit où les apprenants décrochent.
        </p>
        <LessonTable lessons={data.lessons} />
      </section>

      <section className={styles.panel} aria-labelledby="heatmap">
        <h2 id="heatmap">Carte de visionnage</h2>
        {videos.length === 0 || videoId === null ? (
          <p>Ce cours n’a pas de leçon vidéo.</p>
        ) : (
          <>
            <SelectField
              label="Vidéo"
              value={videoId}
              options={videos.map((lesson) => ({
                value: lesson.id,
                label: `${String(lesson.order)}. ${lesson.title}`,
              }))}
              onChange={(event) => {
                setVideoId(event.target.value);
              }}
            />
            <VideoHeatmap
              lessonId={videoId}
              title={videos.find((lesson) => lesson.id === videoId)?.title ?? ""}
            />
          </>
        )}
      </section>
    </>
  );
}

function LessonTable({ lessons }: { lessons: LessonStats[] }) {
  return (
    <div className={styles.tableWrap}>
      <table className={styles.table}>
        <thead>
          <tr>
            <th scope="col">Leçon</th>
            <th scope="col">Type</th>
            <th scope="col" className={styles.number}>
              Vue par
            </th>
            <th scope="col">Terminée par</th>
            <th scope="col" className={styles.number}>
              Vidéo regardée
            </th>
            <th scope="col" className={styles.number}>
              Avis
            </th>
          </tr>
        </thead>
        <tbody>
          {lessons.map((lesson) => (
            <tr key={lesson.id}>
              <td>
                {lesson.order}. {lesson.title}
              </td>
              <td>{KIND_LABELS[lesson.kind]}</td>
              <td className={styles.number}>{lesson.viewers}</td>
              <td>
                <span
                  className={styles.bar}
                  style={{ width: `${String(lesson.completion_rate * 0.8)}px` }}
                  aria-hidden="true"
                />
                {lesson.completions} ({lesson.completion_rate} %)
              </td>
              <td className={styles.number}>
                {lesson.average_watched_percent === null
                  ? "—"
                  : `${String(lesson.average_watched_percent)} %`}
              </td>
              <td className={styles.number}>
                <span title="Utile">👍 {lesson.useful}</span> ·{" "}
                <span title="Pas utile">👎 {lesson.not_useful}</span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function VideoHeatmap({ lessonId, title }: { lessonId: string; title: string }) {
  const heatmap = useHeatmap(lessonId);
  if (heatmap.isPending) return <Loading />;
  if (heatmap.isError) {
    return (
      <Alert tone="error">
        <p>{heatmap.error.message}</p>
      </Alert>
    );
  }
  return <HeatmapChart heatmap={heatmap.data} title={title} />;
}
