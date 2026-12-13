import { useEffect, useRef } from "react";

import type { FormErrors } from "@/lib/formErrors";

import { Alert } from "./Alert";

/**
 * The general error of a form. Each failed submission produces a new
 * `errors` object; focus then moves to this message, so keyboard and screen
 * reader users learn at once that the form was not accepted, and why.
 */
export function FormError({ errors }: { errors: FormErrors }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (errors.form) ref.current?.focus();
  }, [errors]);

  if (!errors.form) return null;
  return (
    <Alert ref={ref} tone="error">
      <p>{errors.form}</p>
    </Alert>
  );
}
