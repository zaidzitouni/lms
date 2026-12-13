import { Link, useParams } from "react-router";

import { ApiError } from "@/api/client";
import type { CourseProgress, LessonDetail } from "@/api/types";
import { CourseOutline } from "@/components/learning/CourseOutline";
import { Markdown } from "@/components/learning/Markdown";
import { DocumentViewer, VideoPlayer } from "@/components/learning/MediaViewers";
import { ProgressBar } from "@/components/learning/ProgressBar";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Loading } from "@/components/ui/Loading";
import { allLessons } from "@/learning/navigation";
import { useCourse, useLesson, useLessonCompletion } from "@/learning/queries";
import { formatMinutes, KIND_LABELS, lessonMinutes } from "@/lib/labels";
import { usePageTitle } from "@/lib/usePageTitle";

import { NotFoundPage } from "./ErrorPages";
import styles from "./LessonPage.module.css";

export function LessonPage() {
  const { lessonId = "" } = useParams();
  const lesson = useLesson(lessonId);
  usePageTitle(lesson.data?.title ?? "Leçon");

  if (lesson.isPending) return <Loading />;
  if (lesson.isError) {
    const error = lesson.error;
    if (error instanceof ApiError && error.status === 404) return <NotFoundPage />;
    if (error instanceof ApiError && error.code === "not_enrolled") {
      return (
        <Alert tone="info" title="Leçon réservée aux inscrits">
          <p>{error.message}</p>
          <p>
            <Link to="/cours">Retour au catalogue</Link>
          </p>
        </Alert>
      );
    }
    return (
      <Alert tone="error">
        <p>{error.message}</p>
      </Alert>
    );
  }
  // `key`: moving to another lesson gives a fresh view (players, messages).
  return <LessonView key={lesson.data.id} lesson={lesson.data} />;
}

function LessonView({ lesson }: { lesson: LessonDetail }) {
  const course = useCourse(lesson.course.slug);
  const completion = useLessonCompletion(lesson);
  const minutes = lessonMinutes(lesson);

  const titles = new Map(
    course.data ? allLessons(course.data).map((item) => [item.id, item.title]) : [],
  );
  const justFinished: CourseProgress | undefined =
    completion.data?.percent === 100 && lesson.completed ? completion.data : undefined;

  return (
    <div className={styles.layout}>
      <nav className={styles.sidebar} aria-label="Plan du cours">
        <h2 className={styles.planTitle}>Plan du cours</h2>
        {course.data?.progress && (
          <ProgressBar progress={course.data.progress} label="Progression dans le cours" />
        )}
        {course.data && (
          <CourseOutline
            modules={course.data.modules}
            linkable
            currentLessonId={lesson.id}
            compact
          />
        )}
      </nav>

      <article className={styles.main}>
        {/* Always visible, also on phones where the plan comes after the lesson. */}
        <p className={styles.breadcrumb}>
          <Link to={`/cours/${lesson.course.slug}`}>{lesson.course.title}</Link>{" "}
          <span aria-hidden="true">›</span> {lesson.module.title}
        </p>
        <h1>{lesson.title}</h1>
        <p className={styles.meta}>
          {KIND_LABELS[lesson.kind]}
          {minutes !== null && ` · ${formatMinutes(minutes)}`}
        </p>

        {lesson.kind === "video" &&
          (lesson.media ? (
            <VideoPlayer lessonId={lesson.id} title={lesson.title} />
          ) : (
            <MissingFile />
          ))}
        {lesson.kind === "document" &&
          (lesson.media ? (
            <DocumentViewer lessonId={lesson.id} title={lesson.title} media={lesson.media} />
          ) : (
            <MissingFile />
          ))}
        {lesson.body.trim() && <Markdown>{lesson.body}</Markdown>}

        <section className={styles.completion} aria-label="Progression">
          {lesson.completed === null ? (
            <p className={styles.preview}>
              Aperçu auteur : votre progression n’est pas enregistrée.
            </p>
          ) : lesson.completed ? (
            <div className={styles.doneRow}>
              <p className={styles.done}>✓ Leçon terminée</p>
              <button
                type="button"
                className={styles.undo}
                disabled={completion.isPending}
                onClick={() => {
                  completion.mutate(false);
                }}
              >
                Marquer comme non terminée
              </button>
            </div>
          ) : (
            <Button
              pending={completion.isPending}
              pendingLabel="Enregistrement…"
              onClick={() => {
                completion.mutate(true);
              }}
            >
              Marquer comme terminée
            </Button>
          )}
          {completion.isError && (
            <Alert tone="error">
              <p>{completion.error.message}</p>
            </Alert>
          )}
          {justFinished && (
            <Alert tone="success" title="Félicitations !">
              <p>Vous avez terminé toutes les leçons de ce cours.</p>
            </Alert>
          )}
        </section>

        <nav className={styles.pager} aria-label="Leçons précédente et suivante">
          {lesson.previous_lesson_id ? (
            <Link to={`/lecons/${lesson.previous_lesson_id}`} rel="prev">
              <span className={styles.pagerLabel}>← Précédente</span>{" "}
              {titles.get(lesson.previous_lesson_id)}
            </Link>
          ) : (
            <span />
          )}
          {lesson.next_lesson_id ? (
            <Link
              to={`/lecons/${lesson.next_lesson_id}`}
              rel="next"
              className={lesson.completed ? styles.nextHighlighted : undefined}
            >
              <span className={styles.pagerLabel}>Suivante →</span>{" "}
              {titles.get(lesson.next_lesson_id)}
            </Link>
          ) : (
            <Link to={`/cours/${lesson.course.slug}`}>
              <span className={styles.pagerLabel}>Fin du cours</span> Retour au programme
            </Link>
          )}
        </nav>
      </article>
    </div>
  );
}

function MissingFile() {
  return (
    <Alert tone="info">
      <p>Le fichier de cette leçon n’a pas encore été ajouté.</p>
    </Alert>
  );
}
