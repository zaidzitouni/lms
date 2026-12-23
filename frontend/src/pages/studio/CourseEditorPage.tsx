import { useState, type SubmitEvent } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";

import { ApiError } from "@/api/client";
import * as studio from "@/api/studio";
import type {
  CourseStatus,
  LearnerLevel,
  LessonKind,
  StudioCourse,
  StudioModule,
} from "@/api/types";
import { useCurrentUser } from "@/auth/session";
import { LessonEditor } from "@/components/studio/LessonEditor";
import { StatusBadge } from "@/components/studio/StatusBadge";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { SelectField, TextField } from "@/components/ui/Field";
import { FormError } from "@/components/ui/FormError";
import { Loading } from "@/components/ui/Loading";
import { NO_ERRORS, toFormErrors, type FormErrors } from "@/lib/formErrors";
import { KIND_LABELS, LEVEL_OPTIONS } from "@/lib/labels";
import { usePageTitle } from "@/lib/usePageTitle";
import { useDeleteCourse, useStudioAction, useStudioCourse, useUsers } from "@/studio/queries";

import { NotFoundPage } from "../ErrorPages";
import styles from "./Studio.module.css";

export function CourseEditorPage() {
  const { courseId = "" } = useParams();
  const course = useStudioCourse(courseId);
  usePageTitle(course.data ? `Studio · ${course.data.title}` : "Studio");

  if (course.isPending) return <Loading />;
  if (course.isError) {
    if (course.error instanceof ApiError && course.error.status === 404) return <NotFoundPage />;
    return (
      <Alert tone="error">
        <p>{course.error.message}</p>
      </Alert>
    );
  }
  return <Editor course={course.data} />;
}

function Editor({ course }: { course: StudioCourse }) {
  const [params, setParams] = useSearchParams();
  const selectedId = params.get("lecon");
  const selected = course.modules
    .flatMap((module) => module.lessons)
    .find((lesson) => lesson.id === selectedId);
  const { user } = useCurrentUser();

  return (
    <>
      <div className={styles.header}>
        <div>
          <p className={styles.breadcrumb}>
            <Link to="/studio">Studio</Link> <span aria-hidden="true">›</span> Cours
          </p>
          <h1>
            {course.title} <StatusBadge status={course.status} />
          </h1>
          <p className={styles.links}>
            <Link to={`/cours/${course.slug}`}>Voir la page du cours</Link>
            <Link to={`/studio/cours/${course.id}/statistiques`}>Statistiques</Link>
            <span className={styles.muted}>
              {course.enrollment_count} inscrit{course.enrollment_count > 1 ? "s" : ""}
            </span>
          </p>
        </div>
        {/* `key`: any change to the course clears an outdated refusal message. */}
        <StatusActions key={lastChange(course)} course={course} />
      </div>

      <DetailsForm course={course} />
      {user?.role === "admin" && <OwnerField course={course} />}
      <Structure
        course={course}
        selectedId={selectedId}
        onSelect={(lessonId) => {
          const next = new URLSearchParams(params);
          if (lessonId) next.set("lecon", lessonId);
          else next.delete("lecon");
          setParams(next, { replace: true });
        }}
      />
      {selected && (
        // `key`: switching lessons starts a fresh editor with that lesson's values.
        <LessonEditor key={selected.id} course={course} lesson={selected} />
      )}
    </>
  );
}

/** The latest change to the course or any of its lessons (ISO strings sort by time). */
function lastChange(course: StudioCourse): string {
  return course.modules
    .flatMap((module) => module.lessons.map((lesson) => lesson.updated_at))
    .reduce((latest, stamp) => (stamp > latest ? stamp : latest), course.updated_at);
}

// --- Status ----------------------------------------------------------------------------

const TRANSITIONS: Record<
  CourseStatus,
  { to: CourseStatus; label: string; variant: "primary" | "secondary" }[]
> = {
  draft: [{ to: "published", label: "Publier", variant: "primary" }],
  published: [
    { to: "archived", label: "Archiver", variant: "secondary" },
    { to: "draft", label: "Repasser en brouillon", variant: "secondary" },
  ],
  archived: [{ to: "published", label: "Republier", variant: "primary" }],
};

function StatusActions({ course }: { course: StudioCourse }) {
  const action = useStudioAction();
  const remove = useDeleteCourse();
  const navigate = useNavigate();
  const [confirmDelete, setConfirmDelete] = useState(false);

  return (
    <div>
      <div className={styles.actions}>
        {TRANSITIONS[course.status].map((transition) => (
          <Button
            key={transition.to}
            variant={transition.variant}
            pending={action.isPending}
            onClick={() => {
              action.mutate(() => studio.setCourseStatus(course.id, transition.to));
            }}
          >
            {transition.label}
          </Button>
        ))}
        {course.structure_deletable &&
          (confirmDelete ? (
            <Button
              variant="danger"
              pending={remove.isPending}
              onClick={() => {
                remove.mutate(course.id, { onSuccess: () => void navigate("/studio") });
              }}
            >
              Confirmer la suppression
            </Button>
          ) : (
            <Button
              variant="danger"
              onClick={() => {
                setConfirmDelete(true);
              }}
            >
              Supprimer le cours
            </Button>
          ))}
      </div>
      {/* Publication refusals name the lesson to fix, in French. */}
      {action.isError && (
        <Alert tone="error">
          <p>{action.error.message}</p>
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

// --- Details -------------------------------------------------------------------------

type DetailField = "title" | "slug" | "summary" | "description" | "topic" | "level" | "tags";

function DetailsForm({ course }: { course: StudioCourse }) {
  const action = useStudioAction();
  const [form, setForm] = useState<Record<DetailField, string>>({
    title: course.title,
    slug: course.slug,
    summary: course.summary,
    description: course.description,
    topic: course.topic,
    level: course.level,
    tags: course.tags.join(", "),
  });
  const [errors, setErrors] = useState<FormErrors>(NO_ERRORS);
  const [saved, setSaved] = useState(false);
  const set = (name: DetailField) => (event: { target: { value: string } }) => {
    setForm({ ...form, [name]: event.target.value });
    setSaved(false);
  };

  function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    setErrors(NO_ERRORS);
    action.mutate(
      () =>
        studio.updateCourse(course.id, {
          ...form,
          level: form.level as LearnerLevel,
          tags: form.tags
            .split(",")
            .map((tag) => tag.trim())
            .filter(Boolean),
        }),
      {
        onSuccess: (updated) => {
          setForm((current) => ({ ...current, slug: updated.slug, tags: updated.tags.join(", ") }));
          setSaved(true);
        },
        onError: (error) => {
          setErrors(
            toFormErrors(error, ["title", "slug", "summary", "description", "topic", "tags"]),
          );
        },
      },
    );
  }

  return (
    <section className={styles.panel} aria-labelledby="details">
      <h2 id="details">Informations</h2>
      {saved && (
        <Alert tone="success">
          <p>Informations enregistrées.</p>
        </Alert>
      )}
      <FormError errors={errors} />
      <form onSubmit={handleSubmit} noValidate>
        <div className={styles.grid2}>
          <TextField
            label="Titre"
            value={form.title}
            onChange={set("title")}
            error={errors.fields.title}
          />
          <TextField
            label="Adresse (slug)"
            hint={`/cours/${form.slug}`}
            value={form.slug}
            onChange={set("slug")}
            error={errors.fields.slug}
          />
          <TextField
            label="Thème"
            value={form.topic}
            onChange={set("topic")}
            error={errors.fields.topic}
          />
          <SelectField
            label="Niveau"
            options={LEVEL_OPTIONS}
            value={form.level}
            onChange={set("level")}
          />
        </div>
        <TextField
          label="Résumé"
          value={form.summary}
          onChange={set("summary")}
          error={errors.fields.summary}
        />
        <TextField
          label="Mots-clés"
          hint="Séparés par des virgules (10 au plus)."
          value={form.tags}
          onChange={set("tags")}
          error={errors.fields.tags}
        />
        <div className={styles.field}>
          <label className={styles.label} htmlFor="course-description">
            Description (Markdown)
          </label>
          <textarea
            id="course-description"
            className={`${styles.textarea} ${styles.code}`}
            value={form.description}
            onChange={set("description")}
          />
        </div>
        <Button type="submit" pending={action.isPending} pendingLabel="Enregistrement…">
          Enregistrer les informations
        </Button>
      </form>
    </section>
  );
}

/** Administrators can give the course to another instructor. */
function OwnerField({ course }: { course: StudioCourse }) {
  const instructors = useUsers({ role: "instructor", limit: 100 });
  const admins = useUsers({ role: "admin", limit: 100 });
  const action = useStudioAction();
  const people = [...(instructors.data?.items ?? []), ...(admins.data?.items ?? [])].filter(
    (person) => person.is_active,
  );
  if (!people.some((person) => person.id === course.owner.id)) {
    people.push({ ...course.owner } as (typeof people)[number]);
  }

  return (
    <section className={styles.panel} aria-labelledby="owner">
      <h2 id="owner">Propriétaire</h2>
      <SelectField
        label="Formateur responsable du cours"
        hint="Seul le propriétaire (et les administrateurs) peut modifier le cours."
        value={course.owner.id}
        disabled={action.isPending}
        options={people.map((person) => ({
          value: person.id,
          label: person.email ? `${person.display_name} (${person.email})` : person.display_name,
        }))}
        onChange={(event) => {
          const ownerId = event.target.value;
          action.mutate(() => studio.setCourseOwner(course.id, ownerId));
        }}
      />
      {action.isError && (
        <Alert tone="error">
          <p>{action.error.message}</p>
        </Alert>
      )}
    </section>
  );
}

// --- Structure ---------------------------------------------------------------------------

const KIND_OPTIONS = (Object.keys(KIND_LABELS) as LessonKind[]).map((kind) => ({
  value: kind,
  label: KIND_LABELS[kind],
}));

/** [a, b, c] moved at index 1 by -1 -> [b, a, c]. */
function moved<T>(items: T[], index: number, delta: -1 | 1): T[] {
  const result = [...items];
  const target = index + delta;
  const a = result[index];
  const b = result[target];
  if (a === undefined || b === undefined) return items;
  result[index] = b;
  result[target] = a;
  return result;
}

function Structure({
  course,
  selectedId,
  onSelect,
}: {
  course: StudioCourse;
  selectedId: string | null;
  onSelect: (lessonId: string | null) => void;
}) {
  const action = useStudioAction();
  const [moduleTitle, setModuleTitle] = useState("");
  const run = (call: () => Promise<StudioCourse>) => {
    action.mutate(call);
  };

  return (
    <section className={styles.panel} aria-labelledby="structure">
      <h2 id="structure">Programme</h2>
      {!course.structure_deletable && (
        <p className={styles.muted}>
          Ce cours a déjà été publié : modules et leçons peuvent être modifiés, réordonnés et
          complétés, mais plus supprimés (la progression des apprenants y fait référence).
        </p>
      )}
      {action.isError && (
        <Alert tone="error">
          <p>{action.error.message}</p>
        </Alert>
      )}

      {course.modules.map((module, index) => (
        <ModuleBlock
          key={module.id}
          course={course}
          module={module}
          index={index}
          busy={action.isPending}
          selectedId={selectedId}
          onSelect={onSelect}
          run={run}
        />
      ))}

      <form
        className={styles.inlineForm}
        onSubmit={(event) => {
          event.preventDefault();
          action.mutate(() => studio.addModule(course.id, moduleTitle), {
            onSuccess: () => {
              setModuleTitle("");
            },
          });
        }}
      >
        <TextField
          label="Nouveau module"
          value={moduleTitle}
          onChange={(event) => {
            setModuleTitle(event.target.value);
          }}
        />
        <Button
          type="submit"
          variant="secondary"
          disabled={!moduleTitle.trim() || action.isPending}
        >
          Ajouter le module
        </Button>
      </form>
    </section>
  );
}

function ModuleBlock({
  course,
  module,
  index,
  busy,
  selectedId,
  onSelect,
  run,
}: {
  course: StudioCourse;
  module: StudioModule;
  index: number;
  busy: boolean;
  selectedId: string | null;
  onSelect: (lessonId: string | null) => void;
  run: (call: () => Promise<StudioCourse>) => void;
}) {
  const [renaming, setRenaming] = useState(false);
  const [title, setTitle] = useState(module.title);
  const [lesson, setLesson] = useState({ title: "", kind: "text" as LessonKind });
  const moduleIds = course.modules.map((item) => item.id);
  const lessonIds = module.lessons.map((item) => item.id);

  return (
    <div className={styles.module}>
      <div className={styles.moduleHead}>
        {renaming ? (
          <form
            className={styles.actions}
            onSubmit={(event) => {
              event.preventDefault();
              run(() => studio.updateModule(module.id, { title }));
              setRenaming(false);
            }}
          >
            <TextField
              label={`Titre du module ${module.position}`}
              value={title}
              onChange={(event) => {
                setTitle(event.target.value);
              }}
            />
            <Button type="submit" className={styles.small}>
              Enregistrer
            </Button>
          </form>
        ) : (
          <h3>
            Module {module.position} · {module.title}
          </h3>
        )}
        <button
          type="button"
          className={styles.iconButton}
          disabled={busy || index === 0}
          aria-label={`Monter le module ${module.title}`}
          onClick={() => {
            run(() => studio.reorderModules(course.id, moved(moduleIds, index, -1)));
          }}
        >
          ↑
        </button>
        <button
          type="button"
          className={styles.iconButton}
          disabled={busy || index === course.modules.length - 1}
          aria-label={`Descendre le module ${module.title}`}
          onClick={() => {
            run(() => studio.reorderModules(course.id, moved(moduleIds, index, 1)));
          }}
        >
          ↓
        </button>
        <button
          type="button"
          className={styles.iconButton}
          onClick={() => {
            setRenaming(!renaming);
          }}
        >
          {renaming ? "Annuler" : "Renommer"}
        </button>
        {course.structure_deletable && (
          <button
            type="button"
            className={styles.iconButton}
            disabled={busy}
            onClick={() => {
              run(() => studio.deleteModule(module.id));
            }}
          >
            Supprimer
          </button>
        )}
      </div>

      {module.lessons.map((item, lessonIndex) => {
        const missing =
          (item.kind === "video" || item.kind === "document") && item.media === null
            ? "fichier manquant"
            : item.kind === "text" && !item.body.trim()
              ? "texte vide"
              : null;
        return (
          <div
            key={item.id}
            className={`${styles.lessonRow} ${item.id === selectedId ? styles.selected : ""}`}
          >
            <span className={styles.badge}>{KIND_LABELS[item.kind]}</span>
            <span className={styles.lessonTitle}>
              {item.title}
              {missing && <span className={styles.warning}> · {missing}</span>}
            </span>
            <button
              type="button"
              className={styles.iconButton}
              disabled={busy || lessonIndex === 0}
              aria-label={`Monter la leçon ${item.title}`}
              onClick={() => {
                run(() => studio.reorderLessons(module.id, moved(lessonIds, lessonIndex, -1)));
              }}
            >
              ↑
            </button>
            <button
              type="button"
              className={styles.iconButton}
              disabled={busy || lessonIndex === module.lessons.length - 1}
              aria-label={`Descendre la leçon ${item.title}`}
              onClick={() => {
                run(() => studio.reorderLessons(module.id, moved(lessonIds, lessonIndex, 1)));
              }}
            >
              ↓
            </button>
            <button
              type="button"
              className={styles.iconButton}
              aria-pressed={item.id === selectedId}
              onClick={() => {
                onSelect(item.id === selectedId ? null : item.id);
              }}
            >
              Modifier<span className="visually-hidden"> la leçon {item.title}</span>
            </button>
            {course.structure_deletable && (
              <button
                type="button"
                className={styles.iconButton}
                disabled={busy}
                onClick={() => {
                  if (item.id === selectedId) onSelect(null);
                  run(() => studio.deleteLesson(item.id));
                }}
              >
                Supprimer<span className="visually-hidden"> la leçon {item.title}</span>
              </button>
            )}
          </div>
        );
      })}

      <form
        className={styles.inlineForm}
        onSubmit={(event) => {
          event.preventDefault();
          run(() => studio.addLesson(module.id, lesson));
          setLesson({ ...lesson, title: "" });
        }}
      >
        <TextField
          label="Nouvelle leçon"
          value={lesson.title}
          onChange={(event) => {
            setLesson({ ...lesson, title: event.target.value });
          }}
        />
        <SelectField
          label="Type"
          options={KIND_OPTIONS}
          value={lesson.kind}
          onChange={(event) => {
            setLesson({ ...lesson, kind: event.target.value as LessonKind });
          }}
        />
        <Button type="submit" variant="secondary" disabled={!lesson.title.trim() || busy}>
          Ajouter la leçon
        </Button>
      </form>
    </div>
  );
}
