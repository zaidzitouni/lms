import type { ModelStatus } from "@/api/types";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { MODEL_STATE_LABELS } from "@/recommendations/lab";
import { useModelStatus, usePrepareModel } from "@/recommendations/queries";

import styles from "./Lab.module.css";

/** State of the sentence-embedding model, and the button that prepares it. */
export function ModelPanel({ initial }: { initial: ModelStatus | null }) {
  const status = useModelStatus(initial);
  const prepare = usePrepareModel();
  const model = status.data;
  if (!model) return null;

  return (
    <section aria-labelledby="lab-model" className={styles.panel}>
      <h2 id="lab-model">Modèle sémantique</h2>
      <p>
        <code>{model.model}</code> · état : <strong>{MODEL_STATE_LABELS[model.state]}</strong>
      </p>
      {model.state === "not_installed" && (
        <p className={styles.muted}>
          Les trois algorithmes à base d’embeddings ont besoin de PyTorch et de Sentence
          Transformers : lancez <code>make install-semantic</code> sur le serveur, puis redémarrez
          l’API. En attendant, ils se replient sur la popularité.
        </p>
      )}
      {(model.state === "not_prepared" || model.state === "error") && (
        <>
          <p className={styles.muted}>
            La préparation télécharge le modèle une fois (environ 470 Mo) puis le charge en mémoire,
            en arrière-plan.
          </p>
          <Button
            pending={prepare.isPending}
            pendingLabel="Démarrage…"
            onClick={() => {
              prepare.mutate();
            }}
          >
            Préparer le modèle
          </Button>
        </>
      )}
      {model.state === "loading" && (
        <p role="status">Préparation en cours : cela peut prendre quelques minutes.</p>
      )}
      {model.error && (
        <Alert tone="error">
          <p>{model.error}</p>
        </Alert>
      )}
      {prepare.isError && (
        <Alert tone="error">
          <p>{prepare.error.message}</p>
        </Alert>
      )}
    </section>
  );
}
