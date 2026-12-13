import styles from "./Loading.module.css";

/** Placeholder while data loads; announced politely to screen readers. */
export function Loading({ label = "Chargement…" }: { label?: string }) {
  return (
    <div className={styles.loading} role="status">
      <span className={styles.spinner} aria-hidden="true" />
      <span>{label}</span>
    </div>
  );
}
