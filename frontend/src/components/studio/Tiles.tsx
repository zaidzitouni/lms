import styles from "@/pages/studio/Studio.module.css";

/** A row of key figures. */
export function Tiles({ items }: { items: { label: string; value: string }[] }) {
  return (
    <ul className={styles.tiles}>
      {items.map((item) => (
        <li key={item.label} className={styles.tile}>
          <span className={styles.tileValue}>{item.value}</span>
          <span className={styles.tileLabel}>{item.label}</span>
        </li>
      ))}
    </ul>
  );
}
