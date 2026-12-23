import { useState, type SubmitEvent } from "react";
import { Link, useNavigate } from "react-router";

import type { LearnerLevel } from "@/api/types";
import { useCurrentUser } from "@/auth/session";
import { StatusBadge } from "@/components/studio/StatusBadge";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { SelectField, TextField } from "@/components/ui/Field";
import { FormError } from "@/components/ui/FormError";
import { Loading } from "@/components/ui/Loading";
import { NO_ERRORS, toFormErrors, type FormErrors } from "@/lib/formErrors";
import { formatDate, LEVEL_OPTIONS } from "@/lib/labels";
import { usePageTitle } from "@/lib/usePageTitle";
import { useCreateCourse, useStudioCourses } from "@/studio/queries";

import styles from "./Studio.module.css";

/** The instructor's courses (every course for an administrator). */
export function StudioHomePage() {
  usePageTitle("Studio");
  const courses = useStudioCourses();
  const { user } = useCurrentUser();
  const [creating, setCreating] = useState(false);
  const isAdmin = user?.role === "admin";

  return (
    <>
      <div className={styles.header}>
        <div>
          <h1>Studio</h1>
          <p className={styles.breadcrumb}>
            {isAdmin ? "Tous les cours de la plateforme" : "Les cours dont vous êtes l’auteur"}
          </p>
        </div>
        {!creating && (
          <Button
            onClick={() => {
              setCreating(true);
            }}
          >
            Nouveau cours
          </Button>
        )}
      </div>

      {creating && (
        <NewCourseForm
          onCancel={() => {
            setCreating(false);
          }}
        />
      )}

      {courses.isPending ? (
        <Loading />
      ) : courses.isError ? (
        <Alert tone="error">
          <p>{courses.error.message}</p>
        </Alert>
      ) : courses.data.items.length === 0 ? (
        <p>Vous n’avez pas encore de cours. Commencez par « Nouveau cours ».</p>
      ) : (
        <div className={styles.tableWrap}>
          <table className={styles.table}>
            <caption className="visually-hidden">Vos cours</caption>
            <thead>
              <tr>
                <th scope="col">Titre</th>
                <th scope="col">Statut</th>
                {isAdmin && <th scope="col">Auteur</th>}
                <th scope="col" className={styles.number}>
                  Leçons
                </th>
                <th scope="col" className={styles.number}>
                  Inscrits
                </th>
                <th scope="col">Modifié le</th>
              </tr>
            </thead>
            <tbody>
              {courses.data.items.map((course) => (
                <tr key={course.id}>
                  <td>
                    <Link to={`/studio/cours/${course.id}`}>{course.title}</Link>
                  </td>
                  <td>
                    <StatusBadge status={course.status} />
                  </td>
                  {isAdmin && <td>{course.owner.display_name}</td>}
                  <td className={styles.number}>{course.lesson_count}</td>
                  <td className={styles.number}>{course.enrollment_count}</td>
                  <td>{formatDate(course.updated_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}

function NewCourseForm({ onCancel }: { onCancel: () => void }) {
  const create = useCreateCourse();
  const navigate = useNavigate();
  const [form, setForm] = useState({ title: "", topic: "", level: "beginner", summary: "" });
  const [errors, setErrors] = useState<FormErrors>(NO_ERRORS);

  function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    setErrors(NO_ERRORS);
    create.mutate(
      {
        title: form.title,
        topic: form.topic,
        level: form.level as LearnerLevel,
        summary: form.summary,
        description: "",
        tags: [],
      },
      {
        onSuccess: (course) => void navigate(`/studio/cours/${course.id}`),
        onError: (error) => {
          setErrors(toFormErrors(error, ["title", "topic", "level", "summary"]));
        },
      },
    );
  }

  return (
    <section className={styles.panel} aria-labelledby="new-course">
      <h2 id="new-course">Nouveau cours</h2>
      <p className={styles.muted}>
        Le cours est créé en brouillon : il reste invisible jusqu’à sa publication.
      </p>
      <FormError errors={errors} />
      <form onSubmit={handleSubmit} noValidate>
        <div className={styles.grid2}>
          <TextField
            label="Titre"
            value={form.title}
            onChange={(event) => {
              setForm({ ...form, title: event.target.value });
            }}
            error={errors.fields.title}
          />
          <TextField
            label="Thème"
            hint="Par exemple : Programmation, Mathématiques."
            value={form.topic}
            onChange={(event) => {
              setForm({ ...form, topic: event.target.value });
            }}
            error={errors.fields.topic}
          />
          <SelectField
            label="Niveau"
            options={LEVEL_OPTIONS}
            value={form.level}
            onChange={(event) => {
              setForm({ ...form, level: event.target.value });
            }}
          />
        </div>
        <TextField
          label="Résumé"
          hint="Une phrase affichée dans le catalogue."
          value={form.summary}
          onChange={(event) => {
            setForm({ ...form, summary: event.target.value });
          }}
          error={errors.fields.summary}
        />
        <div className={styles.actions}>
          <Button type="submit" pending={create.isPending} pendingLabel="Création…">
            Créer le cours
          </Button>
          <Button variant="secondary" onClick={onCancel}>
            Annuler
          </Button>
        </div>
      </form>
    </section>
  );
}
