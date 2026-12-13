import { useState, type SubmitEvent } from "react";
import { Link, useSearchParams } from "react-router";

import type { CatalogueQuery } from "@/api/learning";
import type { CatalogueSort, LearnerLevel } from "@/api/types";
import { CourseCard } from "@/components/learning/CourseCard";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { SelectField, TextField } from "@/components/ui/Field";
import { Loading } from "@/components/ui/Loading";
import { useCatalogue, useTopics } from "@/learning/queries";
import { LEVEL_LABELS, plural } from "@/lib/labels";
import { usePageTitle } from "@/lib/usePageTitle";

import styles from "./CataloguePage.module.css";

export const PAGE_SIZE = 12;

/*
 * The address holds the search, in French: /cours?q=python&niveau=debutant&page=2
 * It is the single source of truth: a search can be bookmarked or shared,
 * and the browser's Back button returns to the previous results.
 */
const LEVEL_PARAMS: Record<string, LearnerLevel> = {
  debutant: "beginner",
  intermediaire: "intermediate",
  avance: "advanced",
};
const SORT_PARAMS: Record<string, CatalogueSort> = {
  pertinence: "relevance",
  recents: "recent",
  titre: "title",
};

function readQuery(params: URLSearchParams): CatalogueQuery & { page: number } {
  const page = Math.max(1, Number.parseInt(params.get("page") ?? "1", 10) || 1);
  return {
    q: params.get("q")?.trim() || undefined,
    topic: params.get("theme") ?? undefined,
    level: LEVEL_PARAMS[params.get("niveau") ?? ""],
    sort: SORT_PARAMS[params.get("tri") ?? ""],
    offset: (page - 1) * PAGE_SIZE,
    limit: PAGE_SIZE,
    page,
  };
}

export function CataloguePage() {
  usePageTitle("Catalogue");
  const [params, setParams] = useSearchParams();
  const { page, ...query } = readQuery(params);
  const catalogue = useCatalogue(query);
  const topics = useTopics();

  /** Change some parameters; any change other than the page returns to page 1. */
  function update(changes: Record<string, string | undefined>) {
    const next = new URLSearchParams(params);
    for (const [key, value] of Object.entries(changes)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    if (!("page" in changes)) next.delete("page");
    setParams(next);
  }

  const pageCount = catalogue.data ? Math.max(1, Math.ceil(catalogue.data.total / PAGE_SIZE)) : 1;
  const pageLink = (target: number) => {
    const next = new URLSearchParams(params);
    if (target > 1) next.set("page", String(target));
    else next.delete("page");
    return `/cours?${next.toString()}`;
  };

  return (
    <>
      <h1>Catalogue</h1>

      {/* `key`: when the address changes (Back button), the field shows it. */}
      <SearchForm
        key={params.get("q") ?? ""}
        initial={params.get("q") ?? ""}
        onSearch={(q) => {
          // Without a query there is no relevance: keep only the title sort.
          const sort = params.get("tri") ?? undefined;
          update({ q, tri: q || sort === "titre" ? sort : undefined });
        }}
      />

      <div className={styles.filters}>
        <SelectField
          label="Thème"
          value={params.get("theme") ?? ""}
          onChange={(event) => {
            update({ theme: event.target.value });
          }}
          options={[
            { value: "", label: "Tous les thèmes" },
            ...(topics.data ?? []).map((topic) => ({ value: topic, label: topic })),
          ]}
        />
        <SelectField
          label="Niveau"
          value={params.get("niveau") ?? ""}
          onChange={(event) => {
            update({ niveau: event.target.value });
          }}
          options={[
            { value: "", label: "Tous les niveaux" },
            ...Object.entries(LEVEL_PARAMS).map(([value, level]) => ({
              value,
              label: LEVEL_LABELS[level],
            })),
          ]}
        />
        <SelectField
          label="Trier par"
          value={params.get("tri") ?? ""}
          onChange={(event) => {
            update({ tri: event.target.value });
          }}
          options={[
            { value: "", label: query.q ? "Pertinence" : "Plus récents" },
            ...(query.q ? [{ value: "recents", label: "Plus récents" }] : []),
            { value: "titre", label: "Titre (A → Z)" },
          ]}
        />
      </div>

      {catalogue.isPending ? (
        <Loading label="Recherche des cours…" />
      ) : catalogue.isError ? (
        <Alert tone="error">
          <p>{catalogue.error.message}</p>
        </Alert>
      ) : (
        <>
          {/* Announced by screen readers whenever the results change. */}
          <p className={styles.count} role="status">
            {catalogue.data.total === 0
              ? "Aucun cours ne correspond à votre recherche."
              : plural(catalogue.data.total, "cours trouvé", "cours trouvés")}
          </p>

          {catalogue.data.total === 0 ? (
            <p>
              <Link to="/cours">Voir tous les cours</Link>
            </p>
          ) : (
            <div
              className={styles.grid}
              aria-busy={catalogue.isPlaceholderData || undefined}
              data-stale={catalogue.isPlaceholderData || undefined}
            >
              {catalogue.data.items.map((course) => (
                <CourseCard key={course.id} course={course} />
              ))}
            </div>
          )}

          {pageCount > 1 && (
            <nav className={styles.pagination} aria-label="Pages de résultats">
              {page > 1 ? <Link to={pageLink(page - 1)}>← Page précédente</Link> : <span />}
              <span>
                Page {page} sur {pageCount}
              </span>
              {page < pageCount ? <Link to={pageLink(page + 1)}>Page suivante →</Link> : <span />}
            </nav>
          )}
        </>
      )}
    </>
  );
}

function SearchForm({ initial, onSearch }: { initial: string; onSearch: (q: string) => void }) {
  const [text, setText] = useState(initial);

  function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    onSearch(text.trim());
  }

  return (
    <form role="search" className={styles.search} onSubmit={handleSubmit}>
      <TextField
        label="Rechercher un cours"
        type="search"
        name="q"
        value={text}
        hint="Par exemple : python, statistiques, « apprentissage automatique », -débutant"
        onChange={(event) => {
          setText(event.target.value);
        }}
      />
      <Button type="submit">Rechercher</Button>
    </form>
  );
}
