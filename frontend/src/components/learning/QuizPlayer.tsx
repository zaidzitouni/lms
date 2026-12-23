import { useState } from "react";

import type { LessonDetail, QuizResult, QuizView } from "@/api/types";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { useSubmitQuiz } from "@/learning/queries";

import styles from "./QuizPlayer.module.css";

/**
 * A quiz: choose answers, submit, read the correction. Right answers come
 * from the server only with the correction, never before (the page source
 * holds none). A new attempt starts from blank answers.
 */
export function QuizPlayer({ lesson, quiz }: { lesson: LessonDetail; quiz: QuizView }) {
  const submit = useSubmitQuiz(lesson);
  const [answers, setAnswers] = useState<Record<string, string[]>>({});
  const [result, setResult] = useState<QuizResult | null>(null);
  const unanswered = quiz.questions.filter((question) => !answers[question.id]?.length).length;

  function toggle(questionId: string, optionId: string, multiple: boolean) {
    const current = answers[questionId] ?? [];
    const next = multiple
      ? current.includes(optionId)
        ? current.filter((id) => id !== optionId)
        : [...current, optionId]
      : [optionId];
    setAnswers({ ...answers, [questionId]: next });
  }

  const graded = new Map(result?.questions.map((item) => [item.question_id, item]));

  return (
    <section className={styles.quiz} aria-labelledby="quiz-title">
      <h2 id="quiz-title" className={styles.title}>
        Quiz · {quiz.questions.length} question{quiz.questions.length > 1 ? "s" : ""}
      </h2>
      <p className={styles.rules}>
        Réussite à partir de {quiz.pass_percent} % : réussir le quiz termine la leçon.
        {quiz.attempts > 0 && quiz.best_percent !== null && (
          <>
            {" "}
            Meilleur score : {quiz.best_percent} % en {quiz.attempts} tentative
            {quiz.attempts > 1 ? "s" : ""}.
          </>
        )}
      </p>

      <form
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          submit.mutate(
            quiz.questions.map((question) => ({
              question_id: question.id,
              option_ids: answers[question.id] ?? [],
            })),
            {
              onSuccess: (graded) => {
                setResult(graded);
              },
            },
          );
        }}
      >
        {quiz.questions.map((question, index) => {
          const correction = graded.get(question.id);
          return (
            <fieldset
              key={question.id}
              className={styles.question}
              data-result={correction ? (correction.correct ? "right" : "wrong") : undefined}
            >
              <legend className={styles.prompt}>
                {index + 1}. {question.prompt}
                {question.multiple && (
                  <span className={styles.multiple}> (plusieurs réponses)</span>
                )}
              </legend>
              {question.options.map((option) => {
                const checked = answers[question.id]?.includes(option.id) ?? false;
                const isRight = correction?.correct_options.includes(option.id);
                return (
                  <label
                    key={option.id}
                    className={styles.option}
                    data-mark={
                      correction ? (isRight ? "right" : checked ? "wrong" : undefined) : undefined
                    }
                  >
                    <input
                      type={question.multiple ? "checkbox" : "radio"}
                      name={question.id}
                      checked={checked}
                      disabled={result !== null}
                      onChange={() => {
                        toggle(question.id, option.id, question.multiple);
                      }}
                    />
                    {option.text}
                    {correction && isRight && <span className={styles.mark}> · bonne réponse</span>}
                  </label>
                );
              })}
              {correction && (
                <p className={styles.verdict}>
                  {correction.correct ? "✓ Correct" : "✗ Incorrect"}
                  {correction.explanation && <> — {correction.explanation}</>}
                </p>
              )}
            </fieldset>
          );
        })}

        {submit.isError && (
          <Alert tone="error">
            <p>{submit.error.message}</p>
          </Alert>
        )}

        {result ? (
          <div role="status">
            <Alert
              tone={result.passed ? "success" : "info"}
              title={`${String(result.score)} / ${String(result.max_score)} · ${String(result.percent)} %`}
            >
              <p>
                {result.passed
                  ? lesson.completed === null || !result.recorded
                    ? "Quiz réussi."
                    : "Quiz réussi : la leçon est terminée."
                  : `Il faut ${String(result.pass_percent)} % pour réussir. Relisez les explications et réessayez.`}
              </p>
              {!result.recorded && <p>Essai auteur : ce résultat n’est pas enregistré.</p>}
            </Alert>
            <Button
              variant="secondary"
              onClick={() => {
                setAnswers({});
                setResult(null);
              }}
            >
              Nouvelle tentative
            </Button>
          </div>
        ) : (
          <div className={styles.submitRow}>
            <Button type="submit" pending={submit.isPending} pendingLabel="Correction…">
              Valider mes réponses
            </Button>
            {unanswered > 0 && (
              <span className={styles.rules}>
                {unanswered} question{unanswered > 1 ? "s" : ""} sans réponse
              </span>
            )}
          </div>
        )}
      </form>
    </section>
  );
}
