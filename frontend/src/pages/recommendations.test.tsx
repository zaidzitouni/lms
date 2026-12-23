/** Step 9 in the interface: recommendations, similar courses and the lab. */

import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import type { AlgorithmInfo, LabCatalogue, PreviewResult } from "@/api/types";
import { detail, page, summary } from "@/test/fixtures";
import { fakeApi, LEA, renderApp } from "@/test/utils";

const CSRF = { body: { csrf_token: "t" }, cookies: { lms_csrf: "t" } };
const ADMIN = { ...LEA, id: "u-admin", display_name: "Alex Admin", role: "admin" } as const;

const NETWORK = summary({ id: "c-net", slug: "reseaux", title: "Réseaux informatiques" });
const DATA = summary({ id: "c-data", slug: "donnees", title: "Python pour les données" });

describe("recommended for you", () => {
  it("shows each course with its reason and records the click", async () => {
    const { calls } = fakeApi({
      "GET /api/me": { body: LEA },
      "GET /api/auth/csrf": CSRF,
      "GET /api/recommendations": {
        body: {
          algorithm: "tfidf",
          effective_algorithm: "tfidf",
          fallback: null,
          items: [
            {
              course: DATA,
              score: 0.41,
              reason: "Parce que vous vous intéressez à « python »",
              filled: false,
            },
            { course: NETWORK, score: 3, reason: "Suivi par 3 apprenants", filled: true },
          ],
        },
      },
      "POST /api/recommendations/clicks": { status: 204 },
      "GET /api/courses/slug/reseaux": { body: { ...detail(), ...NETWORK } },
      "GET /api/courses/c-net/similar": { body: { algorithm: "tfidf", items: [] } },
    });
    renderApp("/");
    const section = await screen.findByRole("region", { name: "Recommandé pour vous" });
    expect(within(section).getByText("Parce que vous vous intéressez à « python »")).toBeVisible();
    expect(within(section).getAllByRole("heading", { level: 3 })).toHaveLength(2);
    await userEvent.click(within(section).getByRole("link", { name: "Réseaux informatiques" }));
    await waitFor(() => {
      expect(calls.find((call) => call.path === "/api/recommendations/clicks")?.body).toEqual({
        course_id: "c-net",
        algorithm: "tfidf",
        position: 1,
        surface: "dashboard",
      });
    });
    expect(
      await screen.findByRole("heading", { level: 1, name: "Réseaux informatiques" }),
    ).toBeVisible();
  });

  it("explains a fallback and points to the profile", async () => {
    fakeApi({
      "GET /api/me": { body: { ...LEA, interests: [] } },
      "GET /api/recommendations": {
        body: {
          algorithm: "tfidf",
          effective_algorithm: "popular",
          fallback: "Profil vide : aucun intérêt déclaré ni cours suivi.",
          items: [{ course: NETWORK, score: 3, reason: "Suivi par 3 apprenants", filled: false }],
        },
      },
    });
    renderApp("/");
    expect(await screen.findByText(/Profil vide/)).toBeVisible();
    expect(screen.getByRole("link", { name: "Indiquer mes centres d’intérêt" })).toHaveAttribute(
      "href",
      "/mon-compte",
    );
  });

  it("is not shown to visitors", async () => {
    const { calls } = fakeApi({ "GET /api/me": { status: 401, body: { detail: "x" } } });
    renderApp("/");
    expect(await screen.findByText("Un catalogue en français")).toBeVisible();
    expect(calls.some((call) => call.path.startsWith("/api/recommendations"))).toBe(false);
  });
});

describe("similar courses", () => {
  it("lists close courses under the programme", async () => {
    fakeApi({
      "GET /api/me": { status: 401, body: { detail: "x" } },
      "GET /api/courses/slug/les-bases-de-python": { body: detail() },
      "GET /api/courses/c-python/similar": { body: { algorithm: "tfidf", items: [DATA] } },
    });
    renderApp("/cours/les-bases-de-python");
    const section = await screen.findByRole("region", { name: "Cours similaires" });
    expect(within(section).getByRole("link", { name: "Python pour les données" })).toBeVisible();
  });
});

// --- Lab --------------------------------------------------------------------------------

const parameter = (overrides: Partial<AlgorithmInfo["parameters"][string]>) => ({
  label: "",
  help: "",
  kind: "number" as const,
  default: 0,
  minimum: 0,
  maximum: 1,
  choices: [],
  ...overrides,
});

const algorithm = (overrides: Partial<AlgorithmInfo>): AlgorithmInfo => ({
  id: "tfidf",
  name: "TF-IDF + cosinus",
  family: "content",
  summary: "La référence lexicale.",
  steps: ["Construire un texte par cours."],
  formula: "score = cos(…)",
  limitations: ["Aucun synonyme."],
  parameters: {},
  semantic: false,
  personalised: true,
  original: true,
  version: "1.0",
  available: true,
  ...overrides,
});

const LAB: LabCatalogue = {
  families: [
    { id: "baselines", name: "Méthodes de référence", description: "" },
    { id: "content", name: "Basées sur le contenu", description: "" },
    { id: "collaborative", name: "Filtrage collaboratif", description: "Étape 10." },
  ],
  algorithms: [
    algorithm({ id: "popular", name: "Popularité", family: "baselines", personalised: false }),
    algorithm({ id: "tfidf" }),
    algorithm({
      id: "tfidf_mmr",
      name: "TF-IDF + MMR",
      parameters: {
        lambda: parameter({ label: "λ (pertinence / diversité)", default: 0.7 }),
        candidate_pool: parameter({
          label: "Candidats MMR",
          kind: "integer",
          default: 30,
          minimum: 1,
          maximum: 200,
        }),
      },
    }),
    algorithm({
      id: "embeddings",
      name: "Embeddings de phrases + cosinus",
      semantic: true,
      available: false,
    }),
  ],
  model: { state: "not_installed", model: "paraphrase-multilingual", revision: "abc", error: null },
  settings: { algorithm: "tfidf", parameters: {}, updated_at: null },
};

const RESULT: PreviewResult = {
  algorithm: "tfidf_mmr",
  effective_algorithm: "tfidf_mmr",
  fallback: null,
  parameters: { lambda: 0.5, candidate_pool: 30 },
  elapsed_ms: 1.25,
  metadata: {},
  catalogue_size: 14,
  candidate_count: 13,
  entries: [
    {
      course_id: "c-data",
      slug: "donnees",
      title: "Python pour les données",
      topic: "Données",
      score: 0.4123,
      reason: "Parce que vous vous intéressez à « pandas »",
      details: { mmr: 0.2061, interest_similarity: 0.5 },
      filled: false,
    },
    {
      course_id: "c-net",
      slug: "reseaux",
      title: "Réseaux informatiques",
      topic: "Réseaux",
      score: 3,
      reason: "Suivi par 3 apprenants",
      details: {},
      filled: true,
    },
  ],
};

function labApi(extra: Parameters<typeof fakeApi>[0] = {}) {
  return fakeApi({
    "GET /api/me": { body: ADMIN },
    "GET /api/auth/csrf": CSRF,
    "GET /api/recommenders": { body: LAB },
    "GET /api/recommenders/model": { body: LAB.model },
    "GET /api/courses": { body: page([DATA, NETWORK]) },
    ...extra,
  });
}

describe("algorithm lab", () => {
  it("is linked from the dashboard and lists families", async () => {
    labApi({
      "GET /api/analytics/overview": {
        body: {
          users: 1,
          published_courses: 1,
          enrollments: 0,
          completed_enrollments: 0,
          active_users_7_days: 0,
          daily_activity: [],
          top_searches: [],
        },
      },
    });
    renderApp("/admin");
    await userEvent.click(
      await screen.findByRole("link", { name: "Algorithmes de recommandation" }),
    );
    const nav = await screen.findByRole("navigation", { name: "Algorithmes" });
    expect(within(nav).getByText("Étape 10.")).toBeVisible();
    // The platform's algorithm is selected and marked.
    const current = within(nav).getByRole("link", { name: /TF-IDF \+ cosinus/ });
    expect(current).toHaveAttribute("aria-current", "page");
    expect(within(current).getByText("plateforme")).toBeVisible();
    expect(screen.getByText(/paramètres par défaut/)).toBeVisible();
    expect(screen.getByText(/make install-semantic/)).toBeVisible();
  });

  it("runs an algorithm on a composed profile", async () => {
    const { calls } = labApi({ "POST /api/recommenders/tfidf_mmr/preview": { body: RESULT } });
    const { router } = renderApp("/admin/algorithmes");
    await userEvent.click(await screen.findByRole("link", { name: "TF-IDF + MMR" }));
    expect(router.state.location.search).toBe("?algorithme=tfidf_mmr");

    await userEvent.type(screen.getByLabelText("Centres d’intérêt"), "pandas, Pandas, réseaux");
    await userEvent.selectOptions(
      await screen.findByLabelText("Cours à ajouter à l’historique"),
      "c-data",
    );
    await userEvent.selectOptions(screen.getByLabelText("Relation au cours"), "completed");
    await userEvent.click(screen.getByRole("button", { name: "Ajouter à l’historique" }));
    expect(screen.getByRole("list", { name: "Historique" })).toHaveTextContent(
      "Python pour les données · Terminé",
    );

    const lambda = screen.getByLabelText("λ (pertinence / diversité)");
    await userEvent.clear(lambda);
    await userEvent.type(lambda, "0.5");
    await userEvent.click(screen.getByRole("button", { name: "Lancer" }));

    const results = await screen.findByRole("region", { name: "Résultat" });
    expect(within(results).getByText("0,412")).toBeVisible();
    expect(within(results).getByText("Score MMR au moment du choix")).toBeVisible();
    expect(within(results).getByText("complément")).toBeVisible();
    expect(within(results).getByText(/2 cours sur 13 candidats \(14/)).toBeVisible();
    expect(calls.find((call) => call.path.endsWith("/preview"))?.body).toEqual({
      interests: ["pandas", "réseaux"],
      history: [{ course_id: "c-data", relation: "completed" }],
      parameters: { lambda: 0.5, candidate_pool: 30 },
      limit: 6,
      fill: true,
    });
  });

  it("keeps the profile when switching algorithm and shows fallbacks", async () => {
    labApi({
      "POST /api/recommenders/embeddings/preview": {
        body: {
          ...RESULT,
          algorithm: "embeddings",
          effective_algorithm: "popular",
          fallback: "Le modèle sémantique n’est pas prêt.",
        },
      },
    });
    renderApp("/admin/algorithmes?algorithme=tfidf");
    await userEvent.type(await screen.findByLabelText("Centres d’intérêt"), "données");
    await userEvent.click(screen.getByRole("link", { name: "Embeddings de phrases + cosinus" }));
    expect(screen.getByLabelText("Centres d’intérêt")).toHaveValue("données");
    expect(screen.getByText(/l’essai se replie sur la popularité/)).toBeVisible();
    expect(screen.getByRole("button", { name: "Utiliser pour les apprenants" })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Lancer" }));
    expect(await screen.findByText("Repli sur « Popularité »")).toBeVisible();
    expect(screen.getByText("Le modèle sémantique n’est pas prêt.")).toBeVisible();
  });

  it("saves only changed parameters as the platform setting", async () => {
    const { calls } = labApi({
      "PUT /api/recommenders/settings": {
        body: {
          algorithm: "tfidf_mmr",
          parameters: { lambda: 0.5 },
          updated_at: "2026-12-23T10:00:00Z",
        },
      },
    });
    renderApp("/admin/algorithmes?algorithme=tfidf_mmr");
    const lambda = await screen.findByLabelText("λ (pertinence / diversité)");
    await userEvent.clear(lambda);
    await userEvent.type(lambda, "0.5");
    await userEvent.click(screen.getByRole("button", { name: "Utiliser pour les apprenants" }));
    expect(
      await screen.findByText(/voient désormais les recommandations de TF-IDF \+ MMR/),
    ).toBeVisible();
    expect(calls.find((call) => call.method === "PUT")?.body).toEqual({
      algorithm: "tfidf_mmr",
      parameters: { lambda: 0.5 },
    });
  });

  it("shows the source code on demand", async () => {
    labApi({
      "GET /api/recommenders/tfidf": {
        body: {
          ...algorithm({}),
          sources: [
            { path: "app/recommenders/tfidf.py", content: "class Tfidf:\n    ..." },
            { path: "app/recommenders/base.py", content: "class Item: ..." },
          ],
        },
      },
    });
    renderApp("/admin/algorithmes");
    await userEvent.click(await screen.findByRole("button", { name: "Lire le code source" }));
    expect(await screen.findByText("app/recommenders/tfidf.py")).toBeVisible();
    expect(screen.getByText(/class Tfidf:/)).toBeVisible();
    expect(screen.getByText(/class Item/)).not.toBeVisible(); // second file stays folded
  });

  it("is refused to learners", async () => {
    fakeApi({ "GET /api/me": { body: LEA } });
    renderApp("/admin/algorithmes");
    expect(await screen.findByText("Accès refusé")).toBeVisible();
  });
});
