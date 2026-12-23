import { Link, useParams } from "react-router";

import { ApiError } from "@/api/client";
import type { CourseProgress, LessonDetail } from "@/api/types";
import { CourseOutline } from "@/components/learning/CourseOutline";
import { Markdown } from "@/components/learning/Markdown";
import { DocumentViewer, VideoPlayer } from "@/components/learning/MediaViewers";
import { ProgressBar } from "@/components/learning/ProgressBar";
import { QuizPlayer } from "@/components/learning/QuizPlayer";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Loading } from "@/components/ui/Loading";
import { allLessons } from "@/learning/navigation";
import {
  useCourse,
  useLesson,
  useLessonCompletion,
  useLessonFeedback,
  useWatchReporter,
} from "@/learning/queries";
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
  const reportWatch = useWatchReporter(lesson);
  const enrolled = lesson.completed !== null; // null: an author's preview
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
          {lesson.kind === "video" && enrolled && lesson.watched_percent !== null && (
            <> · vue à {lesson.watched_percent} %</>
          )}
        </p>

        {lesson.kind === "video" &&
          (lesson.media ? (
            <VideoPlayer
              lessonId={lesson.id}
              title={lesson.title}
              resumeAt={lesson.resume_position_seconds}
              report={enrolled ? reportWatch : undefined}
            />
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
        {lesson.kind === "quiz" && lesson.quiz && <QuizPlayer lesson={lesson} quiz={lesson.quiz} />}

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
          ) : lesson.kind === "quiz" ? (
            <p className={styles.hint}>Réussissez le quiz pour terminer la leçon.</p>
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
          {lesson.kind === "video" && enrolled && !lesson.completed && (
            <p className={styles.hint}>
              La leçon se termine d’elle-même quand vous avez regardé l’essentiel de la vidéo.
            </p>
          )}
          {justFinished && (
            <Alert tone="success" title="Félicitations !">
              <p>Vous avez terminé toutes les leçons de ce cours.</p>
            </Alert>
          )}
        </section>

        {enrolled && <Feedback lesson={lesson} />}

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

/** "Was this lesson useful?" Pressing the selected answer again withdraws it. */
function Feedback({ lesson }: { lesson: LessonDetail }) {
  const feedback = useLessonFeedback(lesson.id);
  const answer = lesson.feedback;
  const choose = (useful: boolean) => {
    feedback.mutate(answer === useful ? null : useful);
  };
  return (
    <section className={styles.feedback} aria-labelledby="feedback-question">
      <p id="feedback-question" className={styles.feedbackQuestion}>
        Cette leçon vous a-t-elle été utile ?
      </p>
      <div className={styles.feedbackButtons}>
        <button
          type="button"
          aria-pressed={answer === true}
          className={styles.choice}
          onClick={() => {
            choose(true);
          }}
        >
          👍 Oui
        </button>
        <button
          type="button"
          aria-pressed={answer === false}
          className={styles.choice}
          onClick={() => {
            choose(false);
          }}
        >
          👎 Non
        </button>
      </div>
      {answer !== null && (
        <p className={styles.hint} role="status">
          Merci, votre avis aide à améliorer le cours et vos recommandations.
        </p>
      )}
      {feedback.isError && (
        <Alert tone="error">
          <p>{feedback.error.message}</p>
        </Alert>
      )}
    </section>
  );
}

function MissingFile() {
  return (
    <Alert tone="info">
      <p>Le fichier de cette leçon n’a pas encore été ajouté.</p>
    </Alert>
  );
}
