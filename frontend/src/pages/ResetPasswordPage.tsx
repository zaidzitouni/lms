import { useMutation } from "@tanstack/react-query";
import { useState, type SubmitEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";

import { confirmPasswordReset } from "@/api/account";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { TextField } from "@/components/ui/Field";
import { FormError } from "@/components/ui/FormError";
import { NO_ERRORS, toFormErrors, type FormErrors } from "@/lib/formErrors";
import { usePageTitle } from "@/lib/usePageTitle";

import type { FlashState } from "./LoginPage";
import { PASSWORD_HINT, PASSWORDS_DIFFER } from "./passwordRules";
import styles from "./Page.module.css";

/** Opened from the link in the reset e-mail: `/reinitialiser-mot-de-passe?token=...` */
export function ResetPasswordPage() {
  usePageTitle("Nouveau mot de passe");
  const [params] = useSearchParams();
  const token = params.get("token");
  const navigate = useNavigate();
  const confirm = useMutation({ mutationFn: confirmPasswordReset });
  const [password, setPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [errors, setErrors] = useState<FormErrors>(NO_ERRORS);

  if (!token) {
    return (
      <div className={styles.card}>
        <h1>Nouveau mot de passe</h1>
        <Alert tone="error">
          <p>Ce lien est incomplet. Utilisez le lien reçu par e-mail, ou demandez-en un nouveau.</p>
        </Alert>
        <Link to="/mot-de-passe-oublie">Demander un nouveau lien</Link>
      </div>
    );
  }

  function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (password !== confirmation) {
      setErrors({ fields: { confirmation: PASSWORDS_DIFFER }, form: null });
      return;
    }
    setErrors(NO_ERRORS);
    confirm.mutate(
      { token: token ?? "", new_password: password },
      {
        onSuccess: () => {
          const state: FlashState = {
            flash: "Votre mot de passe a été modifié. Vous pouvez vous connecter.",
          };
          void navigate("/connexion", { replace: true, state });
        },
        // An expired or already used link answers with the reason in
        // French; it is shown above the form with a way to get a new one.
        onError: (error) => {
          setErrors(toFormErrors(error, ["new_password", "confirmation"]));
        },
      },
    );
  }

  return (
    <div className={styles.card}>
      <h1>Nouveau mot de passe</h1>
      <FormError errors={errors} />
      <form onSubmit={handleSubmit} noValidate>
        <TextField
          label="Nouveau mot de passe"
          type="password"
          name="new_password"
          autoComplete="new-password"
          hint={PASSWORD_HINT}
          value={password}
          onChange={(event) => {
            setPassword(event.target.value);
          }}
          error={errors.fields.new_password}
        />
        <TextField
          label="Confirmation"
          type="password"
          name="confirmation"
          autoComplete="new-password"
          value={confirmation}
          onChange={(event) => {
            setConfirmation(event.target.value);
          }}
          error={errors.fields.confirmation}
        />
        <Button
          type="submit"
          className={styles.fullWidth}
          pending={confirm.isPending}
          pendingLabel="Enregistrement…"
        >
          Enregistrer le mot de passe
        </Button>
      </form>
      <ul className={styles.links}>
        <li>
          <Link to="/mot-de-passe-oublie">Demander un nouveau lien</Link>
        </li>
      </ul>
    </div>
  );
}
