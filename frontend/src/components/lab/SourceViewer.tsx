import { Loading } from "@/components/ui/Loading";
import { useAlgorithmDetail } from "@/recommendations/queries";

import styles from "./Lab.module.css";

/** The algorithm's source files, read from the server (a fixed list per algorithm). */
export function SourceViewer({ algorithm }: { algorithm: string }) {
  const detail = useAlgorithmDetail(algorithm);
  if (detail.isPending) return <Loading />;
  if (detail.isError) return <p className={styles.muted}>{detail.error.message}</p>;
  return (
    <div className={styles.sources}>
      {detail.data.sources.map((source, index) => (
        // The first file is the algorithm itself: open it by default.
        <details key={source.path} open={index === 0}>
          <summary>
            <code>{source.path}</code>
          </summary>
          <pre className={styles.code}>
            <code>{source.content}</code>
          </pre>
        </details>
      ))}
    </div>
  );
}
