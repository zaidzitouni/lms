import { useMutation } from "@tanstack/react-query";
import { useState, type SubmitEvent } from "react";
import { Link } from "react-router";

import { requestPasswordReset } from "@/api/account";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { TextField } from "@/components/ui/Field";
import { FormError } from "@/components/ui/FormError";
import { NO_ERRORS, toFormErrors, type FormErrors } from "@/lib/formErrors";
import { usePageTitle } from "@/lib/usePageTitle";

import styles from "./Page.module.css";

export function ForgotPasswordPage() {
  usePageTitle("Mot de passe oublié");
  const reset = useMutation({ mutationFn: requestPasswordReset });
  const [email, setEmail] = useState("");
  const [errors, setErrors] = useState<FormErrors>(NO_ERRORS);

  function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    setErrors(NO_ERRORS);
    reset.mutate(email, {
      onError: (error) => {
        setErrors(toFormErrors(error, ["email"]));
      },
    });
  }

  return (
    <div className={styles.card}>
      <h1>Mot de passe oublié</h1>
      {reset.isSuccess ? (
        // The server's message is the same whether or not the address has an
        // account, so this page cannot be used to discover who is registered.
        <Alert tone="success" title="Demande enregistrée">
          <p>{reset.data.detail}</p>
        </Alert>
      ) : (
        <>
          <p className={styles.intro}>
            Indiquez l’adresse de votre compte : nous vous enverrons un lien pour choisir un nouveau
            mot de passe.
          </p>
          <FormError errors={errors} />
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
            <Button
              type="submit"
              className={styles.fullWidth}
              pending={reset.isPending}
              pendingLabel="Envoi…"
            >
              Envoyer le lien
            </Button>
          </form>
        </>
      )}
      <ul className={styles.links}>
        <li>
          <Link to="/connexion">Retour à la connexion</Link>
        </li>
      </ul>
    </div>
  );
}
