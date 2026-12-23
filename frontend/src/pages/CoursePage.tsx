import { useState } from "react";
import { Link, useParams } from "react-router";

import { ApiError } from "@/api/client";
import type { CourseDetail } from "@/api/types";
import { useCurrentUser } from "@/auth/session";
import { CourseFacts } from "@/components/learning/CourseCard";
import { CourseOutline } from "@/components/learning/CourseOutline";
import { Markdown } from "@/components/learning/Markdown";
import { ProgressBar } from "@/components/learning/ProgressBar";
import { SimilarCourses } from "@/components/learning/Recommendations";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Loading } from "@/components/ui/Loading";
import { nextLessonId } from "@/learning/navigation";
import { useCourse, useEnrollment, useFavorite } from "@/learning/queries";
import { formatDate } from "@/lib/labels";
import { loginPathFor } from "@/lib/redirect";
import { usePageTitle } from "@/lib/usePageTitle";

import { NotFoundPage } from "./ErrorPages";
import styles from "./CoursePage.module.css";

export function CoursePage() {
  const { slug = "" } = useParams();
  const course = useCourse(slug);
  usePageTitle(course.data?.title ?? "Cours");

  if (course.isPending) return <Loading />;
  if (course.isError) {
    if (course.error instanceof ApiError && course.error.status === 404) return <NotFoundPage />;
    return (
      <Alert tone="error">
        <p>{course.error.message}</p>
      </Alert>
    );
  }
  const data = course.data;
  const linkable = data.enrolled === true || data.can_edit;

  return (
    <div className={styles.layout}>
      <header className={styles.header}>
        <p className={styles.breadcrumb}>
          <Link to="/cours">Catalogue</Link> <span aria-hidden="true">›</span> {data.topic}
        </p>
        <h1>{data.title}</h1>
        <p className={styles.summary}>{data.summary}</p>
        <CourseFacts course={data} />
        <p className={styles.byline}>
          Par {data.owner.display_name}
          {data.published_at && <> · publié le {formatDate(data.published_at)}</>}
        </p>
        {data.favorite !== null && <FavoriteButton course={data} />}
      </header>

      <aside className={styles.panel} aria-label="Inscription">
        <EnrollmentPanel course={data} />
      </aside>

      <div className={styles.content}>
        {data.description && (
          <section aria-labelledby="about">
            <h2 id="about">À propos de ce cours</h2>
            <Markdown>{data.description}</Markdown>
          </section>
        )}
        <section aria-labelledby="programme">
          <h2 id="programme">Programme</h2>
          <CourseOutline modules={data.modules} linkable={linkable} />
        </section>
        {data.status === "published" && <SimilarCourses course={data} />}
      </div>
    </div>
  );
}

/** A toggle: `aria-pressed` tells screen readers whether it is on. */
function FavoriteButton({ course }: { course: CourseDetail }) {
  const favorite = useFavorite(course);
  const on = course.favorite === true;
  return (
    <button
      type="button"
      className={styles.favorite}
      aria-pressed={on}
      disabled={favorite.isPending}
      onClick={() => {
        favorite.mutate(!on);
      }}
    >
      <span aria-hidden="true">{on ? "★" : "☆"}</span>{" "}
      {on ? "Dans vos favoris" : "Ajouter aux favoris"}
    </button>
  );
}

function EnrollmentPanel({ course }: { course: CourseDetail }) {
  const { user } = useCurrentUser();
  const { enroll, leave } = useEnrollment(course);
  const [confirmLeave, setConfirmLeave] = useState(false);
  const next = nextLessonId(course);
  const archived = course.status === "archived";

  if (!user) {
    return (
      <>
        <p>Inscription gratuite. Créez un compte ou connectez-vous pour suivre ce cours.</p>
        <Link className={styles.primaryLink} to={loginPathFor(`/cours/${course.slug}`)}>
          Se connecter pour s’inscrire
        </Link>
      </>
    );
  }

  if (course.enrolled && course.progress) {
    const started = course.progress.completed_lessons > 0;
    const finished = course.progress.percent === 100;
    return (
      <>
        <p className={styles.panelTitle}>Vous suivez ce cours</p>
        <ProgressBar progress={course.progress} label="Progression dans le cours" />
        {course.progress.completed_at && (
          <p className={styles.success}>
            Cours terminé le {formatDate(course.progress.completed_at)}. Bravo !
          </p>
        )}
        {next && (
          <Link className={styles.primaryLink} to={`/lecons/${next}`}>
            {finished ? "Revoir le cours" : started ? "Continuer" : "Commencer"}
          </Link>
        )}
        {archived && (
          <p className={styles.note}>
            Ce cours est archivé : vous gardez votre accès, mais il n’accepte plus de nouvelles
            inscriptions.
          </p>
        )}
        <div className={styles.leave}>
          {confirmLeave ? (
            <>
              <p>Quitter ce cours ? Votre progression est conservée si vous revenez.</p>
              <div className={styles.buttons}>
                <Button
                  variant="danger"
                  pending={leave.isPending}
                  pendingLabel="Désinscription…"
                  onClick={() => {
                    leave.mutate(undefined, {
                      onSettled: () => {
                        setConfirmLeave(false);
                      },
                    });
                  }}
                >
                  Quitter le cours
                </Button>
                <Button
                  variant="secondary"
                  onClick={() => {
                    setConfirmLeave(false);
                  }}
                >
                  Annuler
                </Button>
              </div>
            </>
          ) : (
            <button
              type="button"
              className={styles.textButton}
              onClick={() => {
                setConfirmLeave(true);
              }}
            >
              Quitter ce cours
            </button>
          )}
        </div>
        {leave.isError && (
          <Alert tone="error">
            <p>{leave.error.message}</p>
          </Alert>
        )}
      </>
    );
  }

  return (
    <>
      {course.can_edit && (
        <Alert tone="info">
          <p>Vous êtes l’auteur de ce cours : vous pouvez ouvrir ses leçons en aperçu.</p>
        </Alert>
      )}
      {archived ? (
        <p>Ce cours est archivé et n’accepte plus de nouvelles inscriptions.</p>
      ) : (
        <>
          <p>Inscription gratuite. Votre progression sera enregistrée leçon par leçon.</p>
          <Button
            className={styles.fullWidth}
            pending={enroll.isPending}
            pendingLabel="Inscription…"
            onClick={() => {
              enroll.mutate();
            }}
          >
            S’inscrire à ce cours
          </Button>
        </>
      )}
      {enroll.isError && (
        <Alert tone="error">
          <p>{enroll.error.message}</p>
        </Alert>
      )}
    </>
  );
}
