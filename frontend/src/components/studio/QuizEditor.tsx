import { useState } from "react";

import type { QuizEdit, QuizQuestionEdit, StudioQuiz } from "@/api/types";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { TextField } from "@/components/ui/Field";
import { Loading } from "@/components/ui/Loading";
import styles from "@/pages/studio/Studio.module.css";
import { useSaveQuiz, useStudioQuiz } from "@/studio/queries";
import { quizErrorLines } from "@/studio/quizErrors";

const MAX_OPTIONS = 8;

const blankQuestion = (): QuizQuestionEdit => ({
  prompt: "",
  explanation: "",
  multiple: false,
  options: [
    { text: "", correct: true },
    { text: "", correct: false },
  ],
});

/** The editable copy keeps only what PUT expects (no ids). */
function toEdit(quiz: StudioQuiz): QuizEdit {
  return {
    pass_percent: quiz.pass_percent,
    questions: quiz.questions.map(({ prompt, explanation, multiple, options }) => ({
      prompt,
      explanation,
      multiple,
      options: options.map(({ text, correct }) => ({ text, correct })),
    })),
  };
}

export function QuizEditor({ lessonId }: { lessonId: string }) {
  const quiz = useStudioQuiz(lessonId);
  if (quiz.isPending) return <Loading />;
  if (quiz.isError) {
    return (
      <Alert tone="error">
        <p>{quiz.error.message}</p>
      </Alert>
    );
  }
  return <QuizForm lessonId={lessonId} quiz={quiz.data} />;
}

/**
 * The whole quiz is edited locally then saved in one PUT: the server checks
 * the rules (at least one right answer, exactly one for a single choice…)
 * and answers in French. Saving replaces the questions; past attempts stay.
 */
function QuizForm({ lessonId, quiz }: { lessonId: string; quiz: StudioQuiz }) {
  const save = useSaveQuiz(lessonId);
  const [draft, setDraft] = useState<QuizEdit>(() => toEdit(quiz));
  const [saved, setSaved] = useState(false);

  const change = (next: QuizEdit) => {
    setDraft(next);
    setSaved(false);
  };
  const changeQuestion = (index: number, question: QuizQuestionEdit) => {
    change({
      ...draft,
      questions: draft.questions.map((item, i) => (i === index ? question : item)),
    });
  };

  return (
    <div className={styles.panel}>
      <h3>Questions du quiz</h3>
      {quiz.attempt_count > 0 && (
        <p className={styles.muted}>
          {quiz.attempt_count} tentative{quiz.attempt_count > 1 ? "s" : ""} déjà enregistrée
          {quiz.attempt_count > 1 ? "s" : ""} : elles sont conservées si vous modifiez le quiz.
        </p>
      )}
      <form
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          save.mutate(draft, {
            onSuccess: (result) => {
              setDraft(toEdit(result));
              setSaved(true);
            },
          });
        }}
      >
        <TextField
          label="Score de réussite (%)"
          type="number"
          min={0}
          max={100}
          hint="Un apprenant qui atteint ce score termine la leçon."
          value={draft.pass_percent}
          onChange={(event) => {
            change({ ...draft, pass_percent: Number(event.target.value) });
          }}
        />

        {draft.questions.map((question, index) => (
          <QuestionEditor
            // Questions have no stable id while edited: the index is their identity.
            key={index}
            number={index + 1}
            question={question}
            onChange={(next) => {
              changeQuestion(index, next);
            }}
            onRemove={() => {
              change({ ...draft, questions: draft.questions.filter((_, i) => i !== index) });
            }}
          />
        ))}

        {draft.questions.length === 0 && (
          <p className={styles.warning}>Un quiz sans question ne peut pas être publié.</p>
        )}

        {save.isError && (
          <Alert tone="error">
            <ul>
              {quizErrorLines(save.error).map((line) => (
                <li key={line}>{line}</li>
              ))}
            </ul>
          </Alert>
        )}
        {saved && (
          <Alert tone="success">
            <p>Quiz enregistré.</p>
          </Alert>
        )}
        <div className={styles.actions}>
          <Button
            variant="secondary"
            onClick={() => {
              change({ ...draft, questions: [...draft.questions, blankQuestion()] });
            }}
          >
            Ajouter une question
          </Button>
          <Button type="submit" pending={save.isPending} pendingLabel="Enregistrement…">
            Enregistrer le quiz
          </Button>
        </div>
      </form>
    </div>
  );
}

function QuestionEditor({
  number,
  question,
  onChange,
  onRemove,
}: {
  number: number;
  question: QuizQuestionEdit;
  onChange: (question: QuizQuestionEdit) => void;
  onRemove: () => void;
}) {
  const setOption = (index: number, changes: Partial<{ text: string; correct: boolean }>) => {
    onChange({
      ...question,
      options: question.options.map((option, i) => {
        if (i === index) return { ...option, ...changes };
        // A single-choice question has exactly one right answer.
        if (changes.correct && !question.multiple) return { ...option, correct: false };
        return option;
      }),
    });
  };

  return (
    <fieldset className={styles.question}>
      <legend>Question {number}</legend>
      <TextField
        label="Énoncé"
        value={question.prompt}
        onChange={(event) => {
          onChange({ ...question, prompt: event.target.value });
        }}
      />
      <div className={styles.option}>
        <input
          id={`multiple-${number}`}
          type="checkbox"
          checked={question.multiple}
          onChange={(event) => {
            onChange({ ...question, multiple: event.target.checked });
          }}
        />
        <label htmlFor={`multiple-${number}`}>Plusieurs bonnes réponses possibles</label>
      </div>

      <p className={styles.muted}>Cochez la ou les bonnes réponses.</p>
      {question.options.map((option, index) => (
        <div className={styles.option} key={index}>
          <input
            type={question.multiple ? "checkbox" : "radio"}
            name={`correct-${number}`}
            checked={option.correct}
            aria-label={`Réponse ${index + 1} correcte`}
            onChange={(event) => {
              setOption(index, { correct: event.target.checked });
            }}
          />
          <input
            type="text"
            value={option.text}
            aria-label={`Réponse ${index + 1}`}
            onChange={(event) => {
              setOption(index, { text: event.target.value });
            }}
          />
          <button
            type="button"
            className={styles.iconButton}
            disabled={question.options.length <= 2}
            aria-label={`Retirer la réponse ${index + 1}`}
            onClick={() => {
              onChange({ ...question, options: question.options.filter((_, i) => i !== index) });
            }}
          >
            ×
          </button>
        </div>
      ))}
      <div className={styles.actions}>
        <button
          type="button"
          className={styles.iconButton}
          disabled={question.options.length >= MAX_OPTIONS}
          onClick={() => {
            onChange({ ...question, options: [...question.options, { text: "", correct: false }] });
          }}
        >
          Ajouter une réponse
        </button>
      </div>
      <div className={styles.field}>
        <label className={styles.label} htmlFor={`explanation-${number}`}>
          Explication (affichée après la réponse, facultative)
        </label>
        <textarea
          id={`explanation-${number}`}
          className={styles.textarea}
          rows={2}
          value={question.explanation}
          onChange={(event) => {
            onChange({ ...question, explanation: event.target.value });
          }}
        />
      </div>
      <Button variant="danger" className={styles.small} onClick={onRemove}>
        Supprimer la question {number}
      </Button>
    </fieldset>
  );
}
