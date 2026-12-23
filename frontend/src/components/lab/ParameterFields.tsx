import { useState } from "react";

import type { ParameterSpec } from "@/api/types";
import type { Parameters } from "@/recommendations/lab";

import styles from "./Lab.module.css";

/**
 * A form drawn from the algorithm's own declaration: each parameter brings
 * its French label, help text, bounds and choices. The server checks the
 * values again; the bounds here only guide the input.
 */
export function ParameterFields({
  specs,
  values,
  onChange,
}: {
  specs: Record<string, ParameterSpec>;
  values: Parameters;
  onChange: (values: Parameters) => void;
}) {
  const entries = Object.entries(specs);
  if (entries.length === 0) {
    return <p className={styles.muted}>Cet algorithme n’a pas de paramètre.</p>;
  }
  return (
    <div className={styles.parameters}>
      {entries.map(([name, spec]) => {
        const id = `parameter-${name}`;
        const value = values[name] ?? spec.default;
        return (
          <div key={name} className={styles.parameter}>
            <label htmlFor={id} className={styles.label}>
              {spec.label}
            </label>
            {spec.kind === "choice" ? (
              <select
                id={id}
                value={String(value)}
                aria-describedby={`${id}-help`}
                onChange={(event) => {
                  onChange({ ...values, [name]: event.target.value });
                }}
              >
                {spec.choices.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            ) : (
              <NumberInput
                id={id}
                spec={spec}
                value={Number(value)}
                onChange={(number) => {
                  onChange({ ...values, [name]: number });
                }}
              />
            )}
            <p id={`${id}-help`} className={styles.help}>
              {spec.help}
            </p>
          </div>
        );
      })}
    </div>
  );
}

/**
 * A number field that keeps what is typed. Passing every keystroke through
 * a number would turn an emptied field back into a value at once, making
 * "erase and retype" impossible; the parent hears only of valid numbers.
 */
export function NumberInput({
  id,
  spec,
  value,
  onChange,
}: {
  id: string;
  spec: ParameterSpec;
  value: number;
  onChange: (value: number) => void;
}) {
  const [text, setText] = useState(String(value));
  const parsed = Number(text.replace(",", "."));
  const valid =
    text.trim() !== "" &&
    Number.isFinite(parsed) &&
    (spec.kind !== "integer" || Number.isInteger(parsed)) &&
    (spec.minimum === null || parsed >= spec.minimum) &&
    (spec.maximum === null || parsed <= spec.maximum);
  return (
    <input
      id={id}
      type="text"
      inputMode="decimal"
      value={text}
      aria-invalid={valid ? undefined : true}
      aria-describedby={`${id}-help`}
      onChange={(event) => {
        const next = event.target.value;
        setText(next);
        const number = Number(next.replace(",", "."));
        if (next.trim() !== "" && Number.isFinite(number)) onChange(number);
      }}
    />
  );
}
