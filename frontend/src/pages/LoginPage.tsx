import { useState, type SubmitEvent } from "react";
import { Link, useLocation, useSearchParams } from "react-router";

import { useLogin } from "@/auth/session";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { TextField } from "@/components/ui/Field";
import { FormError } from "@/components/ui/FormError";
import { NO_ERRORS, toFormErrors, type FormErrors } from "@/lib/formErrors";
import { NEXT_PARAM } from "@/lib/redirect";
import { usePageTitle } from "@/lib/usePageTitle";

import styles from "./Page.module.css";

const FIELDS = ["email", "password"] as const;

/** Message passed by another page through navigation state. */
export interface FlashState {
  flash?: string;
}

export function LoginPage() {
  usePageTitle("Connexion");
  const login = useLogin();
  const [params] = useSearchParams();
  const flash = (useLocation().state as FlashState | null)?.flash;

  // "Controlled" inputs: React state holds each value, and every keystroke
  // updates it. The form is therefore always a plain object we can send.
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [errors, setErrors] = useState<FormErrors>(NO_ERRORS);

  function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault(); // stay in the app instead of reloading the page
    setErrors(NO_ERRORS);
    login.mutate(
      { email, password },
      {
        onError: (error) => {
          setErrors(toFormErrors(error, FIELDS));
          setPassword("");
        },
        // On success there is nothing to do here: the user is now known,
        // and the guard of this page sends them to their destination.
      },
    );
  }

  return (
    <div className={styles.card}>
      <h1>Connexion</h1>
      {params.get(NEXT_PARAM) && !flash && (
        <Alert tone="info">
          <p>Connectez-vous pour accéder à cette page.</p>
        </Alert>
      )}
      {flash && (
        <Alert tone="success">
          <p>{flash}</p>
        </Alert>
      )}
      <FormError errors={errors} />

      {/* noValidate: the server is the single source of validation rules and
          answers in French; the browser's own bubbles would use its language. */}
      <form onSubmit={handleSubmit} noValidate>
        <TextField
          label="Adresse e-mail"
          type="email"
          name="email"
          autoComplete="email"
          value={email}
          onChange={(event) => {
            setEmail(event.target.value);
          }}
          error={errors.fields.email}
        />
        <TextField
          label="Mot de passe"
          type="password"
          name="password"
          autoComplete="current-password"
          value={password}
          onChange={(event) => {
            setPassword(event.target.value);
          }}
          error={errors.fields.password}
        />
        <Button
          type="submit"
          className={styles.fullWidth}
          pending={login.isPending}
          pendingLabel="Connexion…"
        >
          Se connecter
        </Button>
      </form>

      <ul className={styles.links}>
        <li>
          <Link to="/mot-de-passe-oublie">Mot de passe oublié ?</Link>
        </li>
        <li>
          Pas encore de compte ? <Link to="/inscription">Créer un compte</Link>
        </li>
      </ul>
    </div>
  );
}
