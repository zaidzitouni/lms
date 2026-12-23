import { useState, type SubmitEvent } from "react";

import * as studio from "@/api/studio";
import type { StudioCourse, StudioLesson } from "@/api/types";
import { Markdown } from "@/components/learning/Markdown";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { TextField } from "@/components/ui/Field";
import { FormError } from "@/components/ui/FormError";
import { NO_ERRORS, toFormErrors, type FormErrors } from "@/lib/formErrors";
import { formatBytes, formatClock, KIND_LABELS } from "@/lib/labels";
import styles from "@/pages/studio/Studio.module.css";
import { useStudioAction, useUpload } from "@/studio/queries";

import { QuizEditor } from "./QuizEditor";

/** Everything about one lesson: title, length, text, file and quiz. */
export function LessonEditor({ course, lesson }: { course: StudioCourse; lesson: StudioLesson }) {
  return (
    <section className={styles.panel} aria-labelledby="lesson-editor">
      <h2 id="lesson-editor">
        {KIND_LABELS[lesson.kind]} · {lesson.title}
      </h2>
      <LessonFields lesson={lesson} />
      {(lesson.kind === "video" || lesson.kind === "document") && <FileField lesson={lesson} />}
      {lesson.kind === "quiz" && <QuizEditor lessonId={lesson.id} />}
      {course.status !== "draft" && (
        <p className={styles.muted}>
          Les modifications sont visibles immédiatement par les apprenants.
        </p>
      )}
    </section>
  );
}

function LessonFields({ lesson }: { lesson: StudioLesson }) {
  const action = useStudioAction();
  const [title, setTitle] = useState(lesson.title);
  const [minutes, setMinutes] = useState(lesson.estimated_minutes?.toString() ?? "");
  const [body, setBody] = useState(lesson.body);
  const [preview, setPreview] = useState(false);
  const [errors, setErrors] = useState<FormErrors>(NO_ERRORS);
  const [saved, setSaved] = useState(false);
  const isText = lesson.kind === "text";

  function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    setErrors(NO_ERRORS);
    setSaved(false);
    const changes: { title: string; body: string; estimated_minutes?: number } = { title, body };
    if (minutes.trim()) changes.estimated_minutes = Number(minutes);
    action.mutate(() => studio.updateLesson(lesson.id, changes), {
      onSuccess: () => {
        setSaved(true);
      },
      onError: (error) => {
        setErrors(toFormErrors(error, ["title", "body", "estimated_minutes"]));
      },
    });
  }

  return (
    <form onSubmit={handleSubmit} noValidate>
      {saved && (
        <Alert tone="success">
          <p>Leçon enregistrée.</p>
        </Alert>
      )}
      <FormError errors={errors} />
      <div className={styles.grid2}>
        <TextField
          label="Titre de la leçon"
          value={title}
          onChange={(event) => {
            setTitle(event.target.value);
            setSaved(false);
          }}
          error={errors.fields.title}
        />
        <TextField
          label="Durée estimée (minutes)"
          type="number"
          min={1}
          inputMode="numeric"
          hint={
            lesson.duration_seconds
              ? `Durée de la vidéo : ${formatClock(lesson.duration_seconds)}.`
              : "Facultatif."
          }
          value={minutes}
          onChange={(event) => {
            setMinutes(event.target.value);
            setSaved(false);
          }}
          error={errors.fields.estimated_minutes}
        />
      </div>
      <div className={styles.field}>
        <div className={styles.actions}>
          <label className={styles.label} htmlFor={`body-${lesson.id}`}>
            {isText
              ? "Texte de la leçon (Markdown)"
              : "Texte d’accompagnement (Markdown, facultatif)"}
          </label>
          <button
            type="button"
            className={styles.iconButton}
            aria-pressed={preview}
            onClick={() => {
              setPreview(!preview);
            }}
          >
            {preview ? "Modifier" : "Aperçu"}
          </button>
        </div>
        {preview ? (
          <div className={styles.panel}>
            {body.trim() ? (
              <Markdown>{body}</Markdown>
            ) : (
              <p className={styles.muted}>Rien à afficher.</p>
            )}
          </div>
        ) : (
          <textarea
            id={`body-${lesson.id}`}
            className={`${styles.textarea} ${styles.code}`}
            rows={isText ? 14 : 5}
            value={body}
            onChange={(event) => {
              setBody(event.target.value);
              setSaved(false);
            }}
            aria-invalid={errors.fields.body ? true : undefined}
          />
        )}
        {errors.fields.body && <p className={styles.warning}>{errors.fields.body}</p>}
      </div>
      <Button type="submit" pending={action.isPending} pendingLabel="Enregistrement…">
        Enregistrer la leçon
      </Button>
    </form>
  );
}

const PHASE_LABELS = {
  preparing: "Préparation de l’envoi…",
  sending: "Envoi du fichier…",
  verifying: "Vérification du fichier…",
} as const;

/**
 * The lesson's file. The browser sends it straight to storage (MinIO) with
 * a signed form; the API then opens it to check it really is an MP4 or a PDF.
 */
function FileField({ lesson }: { lesson: StudioLesson }) {
  const upload = useUpload(lesson.id);
  const remove = useStudioAction();
  const busy =
    upload.phase === "preparing" || upload.phase === "sending" || upload.phase === "verifying";
  const accept = lesson.kind === "video" ? "video/mp4,.mp4,.m4v" : "application/pdf,.pdf";
  const media = lesson.media;

  return (
    <div className={styles.panel}>
      <h3>{lesson.kind === "video" ? "Fichier vidéo (MP4)" : "Document (PDF)"}</h3>
      {media ? (
        <p>
          <strong>{media.original_filename}</strong> · {formatBytes(media.size_bytes)}
          {media.duration_seconds !== null && <> · {formatClock(media.duration_seconds)}</>}
        </p>
      ) : (
        <p className={styles.warning}>
          Aucun fichier : la leçon ne peut pas être publiée sans lui.
        </p>
      )}

      {busy ? (
        <div role="status">
          <p>{PHASE_LABELS[upload.phase as keyof typeof PHASE_LABELS]}</p>
          {upload.phase === "sending" && (
            <progress
              className={styles.progress}
              max={100}
              value={upload.progress}
              aria-label="Progression de l’envoi"
            >
              {upload.progress} %
            </progress>
          )}
          {upload.phase === "sending" && (
            <Button variant="secondary" className={styles.small} onClick={upload.cancel}>
              Annuler l’envoi
            </Button>
          )}
        </div>
      ) : (
        <div className={styles.actions}>
          <label className={styles.label} htmlFor={`file-${lesson.id}`}>
            {media ? "Remplacer le fichier" : "Choisir un fichier"}
          </label>
          <input
            id={`file-${lesson.id}`}
            type="file"
            accept={accept}
            onChange={(event) => {
              const file = event.target.files?.[0];
              if (file) upload.start(file);
              event.target.value = "";
            }}
          />
          {media && (
            <Button
              variant="secondary"
              className={styles.small}
              pending={remove.isPending}
              onClick={() => {
                remove.mutate(() => studio.removeMedia(lesson.id));
              }}
            >
              Retirer le fichier
            </Button>
          )}
        </div>
      )}
      {upload.phase === "done" && (
        <Alert tone="success">
          <p>Fichier envoyé et vérifié.</p>
        </Alert>
      )}
      {upload.error && (
        <Alert tone="error">
          <p>{upload.error}</p>
        </Alert>
      )}
      {remove.isError && (
        <Alert tone="error">
          <p>{remove.error.message}</p>
        </Alert>
      )}
    </div>
  );
}
