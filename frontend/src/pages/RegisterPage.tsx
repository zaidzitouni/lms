import { useState, type ChangeEvent, type SubmitEvent } from "react";
import { Link } from "react-router";

import { useRegister } from "@/auth/session";
import { Button } from "@/components/ui/Button";
import { TextField } from "@/components/ui/Field";
import { FormError } from "@/components/ui/FormError";
import { NO_ERRORS, toFormErrors, type FormErrors } from "@/lib/formErrors";
import { usePageTitle } from "@/lib/usePageTitle";

import { PASSWORD_HINT, PASSWORDS_DIFFER } from "./passwordRules";
import styles from "./Page.module.css";

const FIELDS = ["email", "display_name", "password", "confirmation"] as const;

export function RegisterPage() {
  usePageTitle("Créer un compte");
  const register = useRegister();
  const [form, setForm] = useState({ email: "", display_name: "", password: "", confirmation: "" });
  const [errors, setErrors] = useState<FormErrors>(NO_ERRORS);

  // One handler for every field, keyed by the input's `name`.
  function update(event: ChangeEvent<HTMLInputElement>) {
    setForm({ ...form, [event.target.name]: event.target.value });
  }

  function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    // The only rule the server cannot check: it never sees the confirmation.
    if (form.password !== form.confirmation) {
      setErrors({ fields: { confirmation: PASSWORDS_DIFFER }, form: null });
      return;
    }
    setErrors(NO_ERRORS);
    const data = { email: form.email, display_name: form.display_name, password: form.password };
    register.mutate(data, {
      onError: (error) => {
        setErrors(toFormErrors(error, FIELDS));
      },
    });
  }

  return (
    <div className={styles.card}>
      <h1>Créer un compte</h1>
      <p className={styles.intro}>Gratuit, et prêt en quelques secondes.</p>
      <FormError errors={errors} />
      <form onSubmit={handleSubmit} noValidate>
        <TextField
          label="Nom affiché"
          name="display_name"
          autoComplete="name"
          hint="Visible par les formateurs et les autres apprenants."
          value={form.display_name}
          onChange={update}
          error={errors.fields.display_name}
        />
        <TextField
          label="Adresse e-mail"
          type="email"
          name="email"
          autoComplete="email"
          value={form.email}
          onChange={update}
          error={errors.fields.email}
        />
        <TextField
          label="Mot de passe"
          type="password"
          name="password"
          autoComplete="new-password"
          hint={PASSWORD_HINT}
          value={form.password}
          onChange={update}
          error={errors.fields.password}
        />
        <TextField
          label="Confirmation du mot de passe"
          type="password"
          name="confirmation"
          autoComplete="new-password"
          value={form.confirmation}
          onChange={update}
          error={errors.fields.confirmation}
        />
        <Button
          type="submit"
          className={styles.fullWidth}
          pending={register.isPending}
          pendingLabel="Création du compte…"
        >
          Créer mon compte
        </Button>
      </form>
      <ul className={styles.links}>
        <li>
          Déjà inscrit ? <Link to="/connexion">Se connecter</Link>
        </li>
      </ul>
    </div>
  );
}
