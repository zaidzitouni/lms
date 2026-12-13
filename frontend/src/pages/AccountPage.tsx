import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type SubmitEvent } from "react";
import { useNavigate } from "react-router";

import { deleteAccount, PERSONAL_DATA_URL } from "@/api/account";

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
import { CURRENT_USER_KEY } from "@/lib/queryClient";
import { usePageTitle } from "@/lib/usePageTitle";

import type { FlashState } from "./LoginPage";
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
        <MyData />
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

/** The rights of access (download) and erasure (delete the account). */
function MyData() {
  const client = useQueryClient();
  const navigate = useNavigate();
  const [confirming, setConfirming] = useState(false);
  const [password, setPassword] = useState("");
  const [errors, setErrors] = useState<FormErrors>(NO_ERRORS);
  const remove = useMutation({ mutationFn: deleteAccount });

  function handleDelete(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    setErrors(NO_ERRORS);
    remove.mutate(password, {
      onSuccess: () => {
        client.clear();
        client.setQueryData(CURRENT_USER_KEY, null);
        const state: FlashState = { flash: "Votre compte et vos données ont été supprimés." };
        void navigate("/connexion", { replace: true, state });
      },
      onError: (error) => {
        setPassword("");
        setErrors(toFormErrors(error, ["password"]));
      },
    });
  }

  return (
    <section className={styles.section} aria-labelledby="data-title">
      <h2 id="data-title">Mes données</h2>
      <p className={styles.intro}>
        Votre compte, vos inscriptions, votre progression, vos favoris, vos avis et l’historique de
        votre activité, dans un fichier JSON lisible par d’autres outils.
      </p>
      <p>
        <a href={PERSONAL_DATA_URL} download="mes-donnees.json">
          Télécharger mes données
        </a>
      </p>

      <h3>Supprimer mon compte</h3>
      <p className={styles.intro}>
        Votre compte et vos données personnelles seront effacés définitivement. L’historique
        d’activité est conservé sous forme anonyme, sans lien avec vous, pour les statistiques des
        cours.
      </p>
      {confirming ? (
        <form onSubmit={handleDelete} noValidate>
          <FormError errors={errors} />
          <TextField
            label="Mot de passe, pour confirmer"
            type="password"
            name="password"
            autoComplete="current-password"
            value={password}
            onChange={(event) => {
              setPassword(event.target.value);
            }}
            error={errors.fields.password}
          />
          <div className={styles.actions}>
            <Button
              type="submit"
              variant="danger"
              pending={remove.isPending}
              pendingLabel="Suppression…"
            >
              Supprimer définitivement mon compte
            </Button>
            <Button
              variant="secondary"
              onClick={() => {
                setConfirming(false);
                setErrors(NO_ERRORS);
              }}
            >
              Annuler
            </Button>
          </div>
        </form>
      ) : (
        <Button
          variant="danger"
          onClick={() => {
            setConfirming(true);
          }}
        >
          Supprimer mon compte…
        </Button>
      )}
    </section>
  );
}
