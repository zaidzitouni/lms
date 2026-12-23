import { useState } from "react";
import { Link, useSearchParams } from "react-router";

import type { AlgorithmInfo, LabCatalogue, ParameterSpec, PreviewResult } from "@/api/types";
import { ModelPanel } from "@/components/lab/ModelPanel";
import { NumberInput, ParameterFields } from "@/components/lab/ParameterFields";
import { PreviewTable } from "@/components/lab/PreviewTable";
import { type ComposedHistory, ProfileComposer } from "@/components/lab/ProfileComposer";
import { SourceViewer } from "@/components/lab/SourceViewer";
import styles from "@/components/lab/Lab.module.css";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Loading } from "@/components/ui/Loading";
import { useCatalogue } from "@/learning/queries";
import { formatDate } from "@/lib/labels";
import { usePageTitle } from "@/lib/usePageTitle";
import {
  changedParameters,
  defaultParameters,
  parseInterests,
  withSaved,
  type Parameters,
} from "@/recommendations/lab";
import { useLabCatalogue, usePreview, useSaveSettings } from "@/recommendations/queries";

const LIMIT_SPEC: ParameterSpec = {
  label: "K",
  help: "",
  kind: "integer",
  default: 6,
  minimum: 1,
  maximum: 20,
  choices: [],
};

/**
 * The recommender lab: read how each algorithm works and its source code,
 * run it on a made-up learner, and choose the one learners get.
 *
 * The selected algorithm is in the address (?algorithme=tfidf), so a link
 * can point at one. The composed profile survives a change of algorithm:
 * running several algorithms on the same learner is the point.
 */
export function AdminAlgorithmsPage() {
  usePageTitle("Algorithmes de recommandation");
  const lab = useLabCatalogue();

  if (lab.isPending) return <Loading />;
  if (lab.isError) {
    return (
      <Alert tone="error">
        <p>{lab.error.message}</p>
      </Alert>
    );
  }
  return <Lab data={lab.data} />;
}

function Lab({ data }: { data: LabCatalogue }) {
  const [params, setParams] = useSearchParams();
  const fallbackId = data.settings.algorithm;
  const selected =
    data.algorithms.find((a) => a.id === params.get("algorithme")) ??
    data.algorithms.find((a) => a.id === fallbackId) ??
    data.algorithms[0];
  const names = new Map(data.algorithms.map((a) => [a.id, a.name]));
  const [interests, setInterests] = useState("");
  const [history, setHistory] = useState<ComposedHistory>([]);

  if (!selected) return <p>Aucun algorithme.</p>;

  return (
    <>
      <p>
        <Link to="/admin">Administration</Link>
      </p>
      <h1>Algorithmes de recommandation</h1>
      <PlatformSetting data={data} names={names} />
      <ModelPanel initial={data.model} />

      <div className={styles.layout}>
        <nav aria-label="Algorithmes" className={styles.nav}>
          {data.families.map((family) => {
            const members = data.algorithms.filter((a) => a.family === family.id);
            return (
              <div key={family.id} className={styles.family}>
                <h2>{family.name}</h2>
                {members.length === 0 ? (
                  <p className={styles.muted}>{family.description}</p>
                ) : (
                  <ul>
                    {members.map((algorithm) => (
                      <li key={algorithm.id}>
                        <Link
                          to={`?algorithme=${algorithm.id}`}
                          className={`${styles.algorithmLink} ${algorithm.available ? "" : styles.unavailable}`}
                          aria-current={algorithm.id === selected.id ? "page" : undefined}
                          onClick={(event) => {
                            event.preventDefault();
                            const next = new URLSearchParams(params);
                            next.set("algorithme", algorithm.id);
                            setParams(next, { replace: true });
                          }}
                        >
                          {algorithm.name}
                          {algorithm.id === data.settings.algorithm && (
                            <span className={styles.tag}>plateforme</span>
                          )}
                        </Link>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            );
          })}
        </nav>

        {/* `key`: a new algorithm starts with its own parameters and no result. */}
        <AlgorithmPanel
          key={selected.id}
          algorithm={selected}
          data={data}
          names={names}
          interests={interests}
          onInterests={setInterests}
          history={history}
          onHistory={setHistory}
        />
      </div>
    </>
  );
}

function PlatformSetting({ data, names }: { data: LabCatalogue; names: Map<string, string> }) {
  const { settings } = data;
  const specs = data.algorithms.find((a) => a.id === settings.algorithm)?.parameters ?? {};
  const changed = Object.entries(settings.parameters).map(
    ([name, value]) =>
      `${specs[name]?.label ?? name} = ${typeof value === "number" ? value.toLocaleString("fr-FR") : value}`,
  );
  return (
    <section aria-labelledby="lab-setting" className={styles.panel}>
      <h2 id="lab-setting">Algorithme des apprenants</h2>
      <p>
        Les apprenants voient les recommandations de{" "}
        <strong>{names.get(settings.algorithm) ?? settings.algorithm}</strong>
        {changed.length > 0 ? ` (${changed.join(", ")})` : " (paramètres par défaut)"}.
      </p>
      <p className={styles.muted}>
        {settings.updated_at
          ? `Choisi le ${formatDate(settings.updated_at)}.`
          : "Réglage par défaut : aucun administrateur ne l’a encore modifié."}{" "}
        Pour en changer, testez un algorithme ci-dessous puis « Utiliser pour les apprenants ».
      </p>
    </section>
  );
}

function AlgorithmPanel({
  algorithm,
  data,
  names,
  interests,
  onInterests,
  history,
  onHistory,
}: {
  algorithm: AlgorithmInfo;
  data: LabCatalogue;
  names: Map<string, string>;
  interests: string;
  onInterests: (text: string) => void;
  history: ComposedHistory;
  onHistory: (history: ComposedHistory) => void;
}) {
  const isPlatform = algorithm.id === data.settings.algorithm;
  const [values, setValues] = useState<Parameters>(() =>
    isPlatform ? withSaved(algorithm, data.settings.parameters) : defaultParameters(algorithm),
  );
  const [limit, setLimit] = useState(6);
  const [fill, setFill] = useState(true);
  const [result, setResult] = useState<PreviewResult | null>(null);
  const [showSource, setShowSource] = useState(false);
  const preview = usePreview(algorithm.id);
  const save = useSaveSettings();
  const courses = useCatalogue({ sort: "title", limit: 100 });
  const changed = changedParameters(algorithm, values);
  const sameAsPlatform =
    isPlatform && JSON.stringify(changed) === JSON.stringify(data.settings.parameters);

  return (
    <article aria-labelledby="algorithm-title">
      <section className={styles.panel}>
        <h2 id="algorithm-title">{algorithm.name}</h2>
        <ul className={styles.badges} aria-label="Caractéristiques">
          <li className={styles.tag}>
            {algorithm.personalised ? "Personnalisé" : "Non personnalisé"}
          </li>
          <li className={styles.tag}>{algorithm.original ? "Projet d’origine" : "Nouveau"}</li>
          {algorithm.semantic && <li className={styles.tag}>Modèle sémantique</li>}
          <li className={styles.tag}>Version {algorithm.version}</li>
        </ul>
        <p>{algorithm.summary}</p>
        {!algorithm.available && (
          <Alert tone="info">
            <p>
              Le modèle sémantique n’est pas prêt : l’essai se replie sur la popularité et
              l’algorithme ne peut pas encore être choisi pour les apprenants.
            </p>
          </Alert>
        )}
        <h3>Étapes</h3>
        <ol>
          {algorithm.steps.map((step) => (
            <li key={step}>{step}</li>
          ))}
        </ol>
        <h3>Formule</h3>
        <code className={styles.formula}>{algorithm.formula}</code>
        <h3>Limites</h3>
        <ul>
          {algorithm.limitations.map((limit) => (
            <li key={limit}>{limit}</li>
          ))}
        </ul>
        <button
          type="button"
          className={styles.small}
          aria-expanded={showSource}
          onClick={() => {
            setShowSource(!showSource);
          }}
        >
          {showSource ? "Masquer le code source" : "Lire le code source"}
        </button>
        {showSource && <SourceViewer algorithm={algorithm.id} />}
      </section>

      <section className={styles.panel} aria-labelledby="lab-try">
        <h2 id="lab-try">Essayer</h2>
        <form
          noValidate
          onSubmit={(event) => {
            event.preventDefault();
            preview.mutate(
              { interests: parseInterests(interests), history, parameters: values, limit, fill },
              {
                onSuccess: (next) => {
                  setResult(next);
                },
              },
            );
          }}
        >
          <ProfileComposer
            courses={courses.data?.items ?? []}
            interests={interests}
            onInterests={onInterests}
            history={history}
            onHistory={onHistory}
          />
          <fieldset className={styles.fieldset}>
            <legend>Paramètres</legend>
            <ParameterFields specs={algorithm.parameters} values={values} onChange={setValues} />
            <div className={styles.parameters}>
              <div className={styles.parameter}>
                <label htmlFor="lab-limit" className={styles.label}>
                  Nombre de recommandations K
                </label>
                <NumberInput id="lab-limit" spec={LIMIT_SPEC} value={limit} onChange={setLimit} />
                <p id="lab-limit-help" className={styles.help}>
                  Entre 1 et 20.
                </p>
              </div>
              <div className={styles.parameter}>
                <p className={styles.label}>Liste incomplète</p>
                <label>
                  <input
                    type="checkbox"
                    checked={fill}
                    onChange={(event) => {
                      setFill(event.target.checked);
                    }}
                  />{" "}
                  Compléter avec les cours populaires, comme pour les apprenants
                </label>
              </div>
            </div>
          </fieldset>
          <div className={styles.actions}>
            <Button type="submit" pending={preview.isPending} pendingLabel="Calcul…">
              Lancer
            </Button>
            <Button
              variant="secondary"
              disabled={!algorithm.available || sameAsPlatform}
              pending={save.isPending}
              onClick={() => {
                save.mutate({ algorithm: algorithm.id, parameters: changed });
              }}
            >
              Utiliser pour les apprenants
            </Button>
            {sameAsPlatform && (
              <span className={styles.muted}>Réglage actuel de la plateforme.</span>
            )}
          </div>
        </form>
        {preview.isError && (
          <Alert tone="error">
            <p>{preview.error.message}</p>
          </Alert>
        )}
        {save.isError && (
          <Alert tone="error">
            <p>{save.error.message}</p>
          </Alert>
        )}
        {save.isSuccess && (
          <Alert tone="success">
            <p>Les apprenants voient désormais les recommandations de {algorithm.name}.</p>
          </Alert>
        )}
        {result && <PreviewTable result={result} names={names} />}
      </section>
    </article>
  );
}
