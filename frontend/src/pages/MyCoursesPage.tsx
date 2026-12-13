import { Link } from "react-router";

import { CourseCard } from "@/components/learning/CourseCard";
import { ProgressBar } from "@/components/learning/ProgressBar";
import { Alert } from "@/components/ui/Alert";
import { Loading } from "@/components/ui/Loading";
import { useMyCourses } from "@/learning/queries";
import { usePageTitle } from "@/lib/usePageTitle";

import styles from "./CataloguePage.module.css";

export function MyCoursesPage() {
  usePageTitle("Mes cours");
  const courses = useMyCourses();

  if (courses.isPending) return <Loading />;
  if (courses.isError) {
    return (
      <Alert tone="error">
        <p>{courses.error.message}</p>
      </Alert>
    );
  }

  // Unfinished courses first, then by most recent enrolment.
  const sorted = [...courses.data].sort(
    (a, b) =>
      Number(a.progress.percent === 100) - Number(b.progress.percent === 100) ||
      b.enrolled_at.localeCompare(a.enrolled_at),
  );

  return (
    <>
      <h1>Mes cours</h1>
      {sorted.length === 0 ? (
        <>
          <p>Vous n’êtes inscrit à aucun cours pour l’instant.</p>
          <p>
            <Link to="/cours">Parcourir le catalogue</Link>
          </p>
        </>
      ) : (
        <div className={styles.grid}>
          {sorted.map(({ course, progress }) => (
            <CourseCard
              key={course.id}
              course={course}
              footer={<ProgressBar progress={progress} label={`Progression : ${course.title}`} />}
            />
          ))}
        </div>
      )}
    </>
  );
}
