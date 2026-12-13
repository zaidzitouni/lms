import type { ReactNode, Ref } from "react";

import styles from "./Alert.module.css";

interface AlertProps {
  tone: "error" | "success" | "info";
  title?: string;
  children: ReactNode;
  /** Since React 19, `ref` is an ordinary prop of function components. */
  ref?: Ref<HTMLDivElement>;
}

/**
 * A message box. Errors use `role="alert"` (announced immediately by screen
 * readers); confirmations use `role="status"` (announced politely). The box
 * can receive focus, so a form can move the user to it after a failed submit.
 */
export function Alert({ tone, title, children, ref }: AlertProps) {
  return (
    <div
      ref={ref}
      tabIndex={-1}
      role={tone === "error" ? "alert" : "status"}
      className={`${styles.alert} ${styles[tone]}`}
    >
      {title && <p className={styles.title}>{title}</p>}
      <div>{children}</div>
    </div>
  );
}
