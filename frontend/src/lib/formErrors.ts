/**
 * Turn an error from the API into what a form displays: one message per
 * field, placed under that field, and a general message for the rest.
 */

import { ApiError } from "@/api/client";

export interface FormErrors {
  /** Field name -> French message, for the fields of this form. */
  fields: Record<string, string>;
  /** Message shown at the top of the form, if any. */
  form: string | null;
}

export const NO_ERRORS: FormErrors = { fields: {}, form: null };

const UNEXPECTED = "Une erreur inattendue s’est produite. Réessayez.";

/**
 * @param knownFields fields that the form displays; errors about other
 *   fields (which the user cannot fix in this form) go to the general message.
 */
export function toFormErrors(error: unknown, knownFields: readonly string[]): FormErrors {
  if (!(error instanceof ApiError)) return { fields: {}, form: UNEXPECTED };

  const fields: Record<string, string> = {};
  const others: string[] = [];
  for (const item of error.fieldErrors) {
    if (knownFields.includes(item.field) && !(item.field in fields)) {
      fields[item.field] = item.message;
    } else {
      others.push(item.message);
    }
  }
  // A 422 whose errors were all placed under fields needs no general message
  // beyond a short summary; other errors (401, 409, 429...) show `detail`.
  if (error.fieldErrors.length > 0 && others.length === 0) {
    return { fields, form: "Certains champs sont à corriger." };
  }
  return { fields, form: others.length > 0 ? others.join(" ") : error.message };
}
