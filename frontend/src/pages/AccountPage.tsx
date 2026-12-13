import { useState, type SubmitEvent } from "react";

import type { CurrentUser, LearnerLevel } from "@/api/types";
import {
  useChangePassword,
  useCurrentUser,
  useLogoutOtherDevices,
  useUpdateProfile,
} from "@/auth/session";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { SelectField, TextField } from "@/components/ui/Field";
import { FormError } from "@/components/ui/FormError";
import { NO_ERRORS, toFormErrors, type FormErrors } from "@/lib/formErrors";
import { formatDate, LEVEL_LABELS, ROLE_LABELS } from "@/lib/labels";
import { usePageTitle } from "@/lib/usePageTitle";

import { PASSWORD_HINT, PASSWORDS_DIFFER } from "./passwordRules";
import styles from "./Page.module.css";

/** "My account". Reached only through `RequireAuth`, so a user exists. */
export function AccountPage() {
  usePageTitle("Mon compte");
  const { user } = useCurrentUser();
  if (!user) return null;

  return (
    <>
      <h1>Mon compte</h1>
      <div className={styles.sections}>
        <AccountFacts user={user} />
        <ProfileForm user={user} />
        <PasswordForm />
        <OtherDevices />
      </div>
    </>
  );
}

function AccountFacts({ user }: { user: CurrentUser }) {
  return (
    <section className={styles.section} aria-labelledby="facts-title">
      <h2 id="facts-title">Informations</h2>
      <dl className={styles.facts}>
        <dt>Adresse e-mail</dt>
        <dd>{user.email}</dd>
        <dt>Rôle</dt>
        <dd>{ROLE_LABELS[user.role]}</dd>
        <dt>Membre depuis le</dt>
        <dd>{formatDate(user.created_at)}</dd>
      </dl>
    </section>
  );
}

const LEVEL_OPTIONS = [
  { value: "", label: "Non précisé" },
  ...Object.entries(LEVEL_LABELS).map(([value, label]) => ({ value, label })),
];

function ProfileForm({ user }: { user: CurrentUser }) {
  const update = useUpdateProfile();
  const [displayName, setDisplayName] = useState(user.display_name);
  const [level, setLevel] = useState(user.level ?? "");
  const [interests, setInterests] = useState(user.interests.join(", "));
  const [errors, setErrors] = useState<FormErrors>(NO_ERRORS);
  const [saved, setSaved] = useState(false);

  function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    setErrors(NO_ERRORS);
    setSaved(false);
    update.mutate(
      {
        display_name: displayName,
        level: level === "" ? null : (level as LearnerLevel),
        // "Python, données ,  web" -> ["Python", "données", "web"]; the
        // server also drops duplicates, ignoring case.
        interests: interests
          .split(",")
          .map((item) => item.trim())
          .filter(Boolean),
      },
      {
        onSuccess: (stored) => {
          // Show what the server stored: spaces trimmed, duplicate
          // interests removed ("Python, python" -> "Python").
          setDisplayName(stored.display_name);
          setLevel(stored.level ?? "");
          setInterests(stored.interests.join(", "));
          setSaved(true);
        },
        onError: (error) => {
          setErrors(toFormErrors(error, ["display_name", "level", "interests"]));
        },
      },
    );
  }

  return (
    <section className={styles.section} aria-labelledby="profile-title">
      <h2 id="profile-title">Profil d’apprentissage</h2>
      <p className={styles.intro}>
        Votre niveau et vos centres d’intérêt servent à vous recommander des cours.
      </p>
      {saved && (
        <Alert tone="success">
          <p>Profil enregistré.</p>
        </Alert>
      )}
      <FormError errors={errors} />
      <form onSubmit={handleSubmit} noValidate>
        <TextField
          label="Nom affiché"
          name="display_name"
          value={displayName}
          onChange={(event) => {
            setDisplayName(event.target.value);
          }}
          error={errors.fields.display_name}
        />
        <SelectField
          label="Niveau"
          name="level"
          options={LEVEL_OPTIONS}
          value={level}
          onChange={(event) => {
            setLevel(event.target.value);
          }}
          error={errors.fields.level}
        />
        <TextField
          label="Centres d’intérêt"
          name="interests"
          hint="Séparés par des virgules, par exemple : python, statistiques, web."
          value={interests}
          onChange={(event) => {
            setInterests(event.target.value);
          }}
          error={errors.fields.interests}
        />
        <Button type="submit" pending={update.isPending} pendingLabel="Enregistrement…">
          Enregistrer
        </Button>
      </form>
    </section>
  );
}

function PasswordForm() {
  const change = useChangePassword();
  const empty = { current_password: "", new_password: "", confirmation: "" };
  const [form, setForm] = useState(empty);
  const [errors, setErrors] = useState<FormErrors>(NO_ERRORS);
  const [saved, setSaved] = useState(false);

  function field(name: keyof typeof empty) {
    return {
      name,
      type: "password",
      value: form[name],
      error: errors.fields[name],
      onChange: (event: { target: { value: string } }) => {
        setForm({ ...form, [name]: event.target.value });
      },
    };
  }

  function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaved(false);
    if (form.new_password !== form.confirmation) {
      setErrors({ fields: { confirmation: PASSWORDS_DIFFER }, form: null });
      return;
    }
    setErrors(NO_ERRORS);
    change.mutate(
      { current_password: form.current_password, new_password: form.new_password },
      {
        onSuccess: () => {
          setForm(empty);
          setSaved(true);
        },
        onError: (error) => {
          setErrors(toFormErrors(error, ["current_password", "new_password", "confirmation"]));
        },
      },
    );
  }

  return (
    <section className={styles.section} aria-labelledby="password-title">
      <h2 id="password-title">Mot de passe</h2>
      {saved && (
        <Alert tone="success">
          <p>Mot de passe modifié. Vos autres appareils ont été déconnectés.</p>
        </Alert>
      )}
      <FormError errors={errors} />
      <form onSubmit={handleSubmit} noValidate>
        <TextField
          label="Mot de passe actuel"
          autoComplete="current-password"
          {...field("current_password")}
        />
        <TextField
          label="Nouveau mot de passe"
          autoComplete="new-password"
          hint={PASSWORD_HINT}
          {...field("new_password")}
        />
        <TextField label="Confirmation" autoComplete="new-password" {...field("confirmation")} />
        <Button type="submit" pending={change.isPending} pendingLabel="Modification…">
          Modifier le mot de passe
        </Button>
      </form>
    </section>
  );
}

function OtherDevices() {
  const logoutOthers = useLogoutOtherDevices();
  return (
    <section className={styles.section} aria-labelledby="devices-title">
      <h2 id="devices-title">Appareils connectés</h2>
      <p className={styles.intro}>
        Vous avez utilisé un ordinateur partagé ? Fermez toutes les sessions sauf celle-ci.
      </p>
      {logoutOthers.isSuccess && (
        <Alert tone="success">
          <p>Vos autres appareils ont été déconnectés.</p>
        </Alert>
      )}
      {logoutOthers.isError && (
        <Alert tone="error">
          <p>{logoutOthers.error.message}</p>
        </Alert>
      )}
      <Button
        variant="danger"
        pending={logoutOthers.isPending}
        pendingLabel="Déconnexion…"
        onClick={() => {
          logoutOthers.mutate();
        }}
      >
        Déconnecter mes autres appareils
      </Button>
    </section>
  );
}
