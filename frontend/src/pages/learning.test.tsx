/** The learner pages: catalogue, course, lesson, my courses. */

import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { formatBytes, formatMinutes, plural } from "@/lib/labels";
import { detail, lesson, mediaLink, myCourse, page, summary, VIDEO_MEDIA } from "@/test/fixtures";
import { ANONYMOUS, fakeApi, LEA, renderApp } from "@/test/utils";

const CSRF = { body: { csrf_token: "t" }, cookies: { lms_csrf: "t" } };

describe("French formatting", () => {
  it.each([
    [45, "45 min"],
    [60, "1 h"],
    [95, "1 h 35"],
    [125, "2 h 05"],
  ])("%i minutes -> %s", (minutes, text) => {
    expect(formatMinutes(minutes)).toBe(text);
  });

  it("writes sizes and plurals the French way", () => {
    expect(formatBytes(2_202_009)).toBe("2,1 Mo");
    expect(formatBytes(1024 ** 3)).toBe("1 Go");
    expect(plural(0, "leçon")).toBe("0 leçon");
    expect(plural(1, "leçon")).toBe("1 leçon");
    expect(plural(2, "leçon")).toBe("2 leçons");
  });
});

describe("catalogue", () => {
  it("lists courses with their facts, for visitors too", async () => {
    fakeApi({
      "GET /api/me": ANONYMOUS,
      "GET /api/courses": { body: page([summary()]) },
      "GET /api/courses/topics": { body: ["Programmation"] },
    });
    renderApp("/cours");
    const card = (await screen.findByRole("link", { name: "Les bases de Python" })).closest(
      "article",
    );
    expect(card).not.toBeNull();
    const facts = within(card as HTMLElement).getByRole("list", {
      name: "Caractéristiques du cours",
    });
    expect(facts).toHaveTextContent("Programmation");
    expect(facts).toHaveTextContent("Débutant");
    expect(facts).toHaveTextContent("1 h 35");
    expect(facts).toHaveTextContent("3 leçons");
    expect(screen.getByRole("status")).toHaveTextContent("1 cours trouvé");
  });

  it("keeps the search in the address and sends it to the API", async () => {
    const { calls } = fakeApi({
      "GET /api/me": ANONYMOUS,
      "GET /api/courses": { body: page([summary()]) },
      "GET /api/courses/topics": { body: ["Programmation", "Mathématiques"] },
    });
    const { router } = renderApp("/cours");
    await userEvent.type(await screen.findByLabelText("Rechercher un cours"), "boucles");
    await userEvent.click(screen.getByRole("button", { name: "Rechercher" }));
    await userEvent.selectOptions(screen.getByLabelText("Niveau"), "Débutant");

    await waitFor(() => {
      expect(router.state.location.search).toBe("?q=boucles&niveau=debutant");
    });
    await waitFor(() => {
      expect(calls.at(-1)?.path).toBe("/api/courses?q=boucles&level=beginner&offset=0&limit=12");
    });
  });

  it("explains an empty result", async () => {
    fakeApi({
      "GET /api/me": ANONYMOUS,
      "GET /api/courses?q=quantique&offset=0&limit=12": { body: page([], 0) },
      "GET /api/courses/topics": { body: [] },
    });
    renderApp("/cours?q=quantique");
    expect(await screen.findByText("Aucun cours ne correspond à votre recherche.")).toHaveAttribute(
      "role",
      "status",
    );
    expect(screen.getByRole("link", { name: "Voir tous les cours" })).toBeVisible();
  });

  it("shows page 2 of 3 with links both ways", async () => {
    fakeApi({
      "GET /api/me": ANONYMOUS,
      "GET /api/courses": { body: page([summary()], 25) },
      "GET /api/courses/topics": { body: [] },
    });
    renderApp("/cours?page=2");
    const pager = await screen.findByRole("navigation", { name: "Pages de résultats" });
    expect(pager).toHaveTextContent("Page 2 sur 3");
    expect(within(pager).getByRole("link", { name: "← Page précédente" })).toHaveAttribute(
      "href",
      "/cours",
    );
    expect(within(pager).getByRole("link", { name: "Page suivante →" })).toHaveAttribute(
      "href",
      "/cours?page=3",
    );
  });
});

describe("course page", () => {
  it("invites visitors to log in and come back", async () => {
    fakeApi({
      "GET /api/me": ANONYMOUS,
      "GET /api/courses/slug/les-bases-de-python": { body: detail() },
    });
    renderApp("/cours/les-bases-de-python");
    expect(
      await screen.findByRole("heading", { name: "Les bases de Python", level: 1 }),
    ).toBeVisible();
    expect(screen.getByRole("link", { name: "Se connecter pour s’inscrire" })).toHaveAttribute(
      "href",
      "/connexion?suite=%2Fcours%2Fles-bases-de-python",
    );
    // Lessons are listed but cannot be opened before enrolment.
    expect(screen.getByText("Installer Python")).toBeVisible();
    expect(screen.queryByRole("link", { name: "Installer Python" })).toBeNull();
    // The description is Markdown.
    // The Markdown renderer is loaded on demand: wait for it.
    expect((await screen.findByText("progressif")).tagName).toBe("STRONG");
  });

  it("enrols, then offers to start with the first lesson", async () => {
    let enrolled = false;
    const { calls } = fakeApi({
      "GET /api/me": { body: LEA },
      "GET /api/auth/csrf": CSRF,
      "GET /api/courses/slug/les-bases-de-python": () => ({ body: detail({ enrolled }) }),
      "PUT /api/courses/c-python/enrollment": () => {
        enrolled = true;
        return { body: { course_id: "c-python", enrolled_at: "2026-12-13T10:00:00Z" } };
      },
    });
    renderApp("/cours/les-bases-de-python");
    await userEvent.click(await screen.findByRole("button", { name: "S’inscrire à ce cours" }));

    expect(await screen.findByRole("link", { name: "Commencer" })).toHaveAttribute(
      "href",
      "/lecons/l1",
    );
    expect(screen.getByRole("link", { name: "Installer Python" })).toBeVisible();
    expect(calls.some((call) => call.method === "PUT")).toBe(true);
  });

  it("continues at the first unfinished lesson and confirms before leaving", async () => {
    const { calls } = fakeApi({
      "GET /api/me": { body: LEA },
      "GET /api/auth/csrf": CSRF,
      "GET /api/courses/slug/les-bases-de-python": {
        body: detail({ enrolled: true, done: ["l1"] }),
      },
      "DELETE /api/courses/c-python/enrollment": { status: 204 },
    });
    renderApp("/cours/les-bases-de-python");
    expect(await screen.findByRole("link", { name: "Continuer" })).toHaveAttribute(
      "href",
      "/lecons/l2",
    );
    expect(screen.getByText(/33 % · 1 leçon terminée sur 3/)).toBeVisible();
    expect(screen.getByText("(terminée)")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Quitter ce cours" }));
    expect(calls.some((call) => call.method === "DELETE")).toBe(false);
    await userEvent.click(screen.getByRole("button", { name: "Quitter le cours" }));
    await waitFor(() => {
      expect(calls.some((call) => call.method === "DELETE")).toBe(true);
    });
  });

  it("shows a French not-found page for an unknown course", async () => {
    fakeApi({
      "GET /api/me": ANONYMOUS,
      "GET /api/courses/slug/inconnu": {
        status: 404,
        body: { detail: "Cours introuvable.", code: "not_found" },
      },
    });
    renderApp("/cours/inconnu");
    expect(await screen.findByRole("heading", { name: "Page introuvable" })).toBeVisible();
  });
});

describe("lesson page", () => {
  it("renders Markdown safely and marks the lesson as completed", async () => {
    let completed = false;
    const { calls } = fakeApi({
      "GET /api/me": { body: LEA },
      "GET /api/auth/csrf": CSRF,
      "GET /api/lessons/l1": () => ({ body: lesson({ completed }) }),
      "GET /api/courses/slug/les-bases-de-python": () => ({
        body: detail({ enrolled: true, done: completed ? ["l1"] : [] }),
      }),
      "PUT /api/lessons/l1/progress": (call) => {
        completed = (call.body as { completed: boolean }).completed;
        return {
          body: { completed_lessons: 1, total_lessons: 3, percent: 33, completed_at: null },
        };
      },
    });
    renderApp("/lecons/l1");

    expect(
      await screen.findByRole("heading", { name: "Installer Python", level: 1 }),
    ).toBeVisible();
    // "## Objectif" becomes a level-2 heading; code is rendered as code.
    expect(await screen.findByRole("heading", { name: "Objectif", level: 2 })).toBeVisible();
    expect(screen.getByText('print("Bonjour")').tagName).toBe("CODE");
    // Raw HTML is shown as text, never executed.
    expect(document.querySelector("article script")).toBeNull();
    expect((window as { hacked?: boolean }).hacked).toBeUndefined();

    await userEvent.click(screen.getByRole("button", { name: "Marquer comme terminée" }));
    expect(await screen.findByText("✓ Leçon terminée")).toBeVisible();
    expect(calls.find((call) => call.method === "PUT")?.body).toEqual({ completed: true });

    // The plan in the sidebar is refreshed with the server's progress.
    const plan = screen.getByRole("navigation", { name: "Plan du cours" });
    expect(await within(plan).findByText(/33 %/)).toBeVisible();
    expect(within(plan).getByRole("link", { name: "Installer Python" })).toHaveAttribute(
      "aria-current",
      "page",
    );

    // Next lesson, named from the plan.
    const pager = screen.getByRole("navigation", { name: "Leçons précédente et suivante" });
    expect(within(pager).getByRole("link", { name: /Suivante → Démonstration/ })).toHaveAttribute(
      "href",
      "/lecons/l2",
    );
  });

  it("puts the tick back if the server refuses", async () => {
    fakeApi({
      "GET /api/me": { body: LEA },
      "GET /api/auth/csrf": CSRF,
      "GET /api/lessons/l1": { body: lesson() },
      "GET /api/courses/slug/les-bases-de-python": { body: detail({ enrolled: true }) },
      "PUT /api/lessons/l1/progress": {
        status: 503,
        body: { detail: "La base de données est momentanément indisponible.", code: "unavailable" },
      },
    });
    renderApp("/lecons/l1");
    await userEvent.click(await screen.findByRole("button", { name: "Marquer comme terminée" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("momentanément indisponible");
    expect(screen.getByRole("button", { name: "Marquer comme terminée" })).toBeVisible();
  });

  it("explains that a lesson needs enrolment", async () => {
    fakeApi({
      "GET /api/me": { body: LEA },
      "GET /api/lessons/l1": {
        status: 403,
        body: {
          detail: "Inscrivez-vous au cours pour accéder à ses leçons.",
          code: "not_enrolled",
        },
      },
    });
    renderApp("/lecons/l1");
    expect(await screen.findByText("Leçon réservée aux inscrits")).toBeVisible();
    expect(screen.getByText("Inscrivez-vous au cours pour accéder à ses leçons.")).toBeVisible();
  });

  it("sends visitors to the login page", async () => {
    fakeApi({ "GET /api/me": ANONYMOUS });
    const { router } = renderApp("/lecons/l1");
    await screen.findByRole("heading", { name: "Connexion" });
    expect(router.state.location.search).toBe("?suite=%2Flecons%2Fl1");
  });

  it("plays the video from its signed address and renews it when it expires", async () => {
    let links = 0;
    fakeApi({
      "GET /api/me": { body: LEA },
      "GET /api/lessons/l2": {
        body: lesson({
          id: "l2",
          title: "Démonstration",
          kind: "video",
          body: "",
          media: VIDEO_MEDIA,
        }),
      },
      "GET /api/courses/slug/les-bases-de-python": { body: detail({ enrolled: true }) },
      "GET /api/lessons/l2/media": () => {
        links += 1;
        return { body: mediaLink(`http://localhost:9000/lms-media/demo.mp4?sig=${links}`) };
      },
    });
    renderApp("/lecons/l2");
    const video = await screen.findByLabelText<HTMLVideoElement>("Vidéo : Démonstration");
    const first = video.getAttribute("src");
    expect(first).toMatch(/^http:\/\/localhost:9000\/lms-media\/demo\.mp4\?sig=\d$/);
    const before = links;

    // The store refuses a range request: expired signature.
    fireEvent.error(video);
    await waitFor(() => {
      expect(screen.getByLabelText("Vidéo : Démonstration").getAttribute("src")).not.toBe(first);
    });
    expect(links).toBe(before + 1);

    // A new failure right after a renewal means the file cannot be played:
    // a French message, and no endless loop of new addresses.
    fireEvent.error(screen.getByLabelText("Vidéo : Démonstration"));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Cette vidéo ne peut pas être lue pour le moment.",
    );
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(links).toBe(before + 1);
  });

  it("shows a PDF with a link to open it in a new tab", async () => {
    fakeApi({
      "GET /api/me": { body: LEA },
      "GET /api/lessons/l3": {
        body: lesson({
          id: "l3",
          title: "Aide-mémoire",
          kind: "document",
          body: "",
          media: {
            ...VIDEO_MEDIA,
            content_type: "application/pdf",
            original_filename: "aide-memoire.pdf",
          },
        }),
      },
      "GET /api/courses/slug/les-bases-de-python": { body: detail({ enrolled: true }) },
      "GET /api/lessons/l3/media": { body: mediaLink("http://localhost:9000/x.pdf?sig=1") },
    });
    renderApp("/lecons/l3");
    expect(await screen.findByTitle("Document : Aide-mémoire")).toHaveAttribute(
      "src",
      "http://localhost:9000/x.pdf?sig=1",
    );
    expect(
      screen.getByRole("link", { name: "Ouvrir le document dans un nouvel onglet" }),
    ).toHaveAttribute("target", "_blank");
    expect(screen.getByText(/aide-memoire\.pdf · PDF · 2,1 Mo/)).toBeVisible();
  });
});

describe("my courses", () => {
  it("lists unfinished courses first, with their progress", async () => {
    fakeApi({
      "GET /api/me": { body: LEA },
      "GET /api/me/courses": {
        body: [myCourse(100, { id: "c2", slug: "stats", title: "Statistiques" }), myCourse(33)],
      },
    });
    renderApp("/mes-cours");
    const titles = await screen.findAllByRole("heading", { level: 2 });
    expect(titles.map((title) => title.textContent)).toEqual([
      "Les bases de Python",
      "Statistiques",
    ]);
    expect(screen.getByRole("progressbar", { name: "Progression : Statistiques" })).toHaveAttribute(
      "value",
      "100",
    );
  });

  it("points to the catalogue when there is nothing yet", async () => {
    fakeApi({ "GET /api/me": { body: LEA }, "GET /api/me/courses": { body: [] } });
    renderApp("/mes-cours");
    expect(await screen.findByRole("link", { name: "Parcourir le catalogue" })).toBeVisible();
  });
});
