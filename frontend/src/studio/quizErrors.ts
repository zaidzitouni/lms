import { ApiError } from "@/api/client";

const FIELD_NAMES: Record<string, string> = {
  prompt: "énoncé",
  explanation: "explication",
  options: "réponses",
  text: "texte",
  pass_percent: "score de réussite",
};

/**
 * Validation errors point at a path such as "questions.1.options.0.text";
 * turn it into "Question 2, réponse 1 : …" so the author knows where to look.
 */
export function quizErrorLines(error: Error): string[] {
  if (!(error instanceof ApiError) || error.fieldErrors.length === 0) return [error.message];
  return error.fieldErrors.map(({ field, message }) => {
    const parts = field.split(".");
    const where: string[] = [];
    for (let i = 0; i < parts.length; i += 1) {
      const part = parts[i] ?? "";
      const index = Number(parts[i + 1]);
      if (part === "questions" && Number.isInteger(index)) {
        where.push(`Question ${String(index + 1)}`);
        i += 1;
      } else if (part === "options" && Number.isInteger(index)) {
        where.push(`réponse ${String(index + 1)}`);
        i += 1;
      } else if (FIELD_NAMES[part]) {
        where.push(FIELD_NAMES[part]);
      }
    }
    return where.length ? `${where.join(", ")} : ${message}` : message;
  });
}
