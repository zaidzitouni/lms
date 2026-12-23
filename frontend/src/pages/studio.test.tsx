/** Step 8 in the interface: studio, quizzes, statistics and administration. */

import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type {
  AdminUser,
  CourseAnalytics,
  QuizResult,
  QuizView,
  StudioCourse,
  StudioLesson,
  StudioQuiz,
} from "@/api/types";
import { detail, lesson, page, VIDEO_MEDIA } from "@/test/fixtures";
import { fakeApi, LEA, renderApp, type FakeResponse, type RecordedCall } from "@/test/utils";

const CSRF = { body: { csrf_token: "t" }, cookies: { lms_csrf: "t" } };
const CLAIRE = {
  ...LEA,
  id: "u-claire",
  display_name: "Claire Formatrice",
  role: "instructor",
} as const;
const ADMIN = { ...LEA, id: "u-admin", display_name: "Alex Admin", role: "admin" } as const;

function studioLesson(overrides: Partial<StudioLesson> = {}): StudioLesson {
  return {
    id: "l1",
    title: "Installer Python",
    kind: "text",
    position: 1,
    body: "Du texte.",
    duration_seconds: null,
    estimated_minutes: 10,
    updated_at: "2026-12-01T10:00:00Z",
    media: null,
    pass_percent: null,
    ...overrides,
  };
}

function studioCourse(overrides: Partial<StudioCourse> = {}): StudioCourse {
  return {
    id: "c1",
    slug: "les-bases-de-python",
    title: "Les bases de Python",
    summary: "Pour débuter.",
    description: "",
    topic: "Programmation",
    level: "beginner",
    tags: ["python"],
    status: "draft",
    owner: { id: CLAIRE.id, display_name: CLAIRE.display_name },
    published_at: null,
    created_at: "2026-12-01T10:00:00Z",
    updated_at: "2026-12-01T10:00:00Z",
    modules: [
      {
        id: "m1",
        title: "Premiers pas",
        description: "",
        position: 1,
        lessons: [
          studioLesson(),
          studioLesson({ id: "l2", title: "Démonstration", kind: "video", position: 2, body: "" }),
        ],
      },
      { id: "m2", title: "Aller plus loin", description: "", position: 2, lessons: [] },
    ],
    enrollment_count: 0,
    structure_deletable: true,
    ...overrides,
  };
}

function authorApi(
  extra: Record<string, FakeResponse | ((call: RecordedCall) => FakeResponse)> = {},
) {
  return fakeApi({
    "GET /api/me": { body: CLAIRE },
    "GET /api/auth/csrf": CSRF,
    "GET /api/studio/courses/c1": { body: studioCourse() },
    ...extra,
  });
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("access", () => {
  it("shows the studio link to instructors only, and refuses learners", async () => {
    fakeApi({ "GET /api/me": { body: LEA }, "GET /api/courses": { body: page([]) } });
    renderApp("/studio");
    expect(await screen.findByText("Accès refusé")).toBeVisible();
    expect(screen.queryByRole("link", { name: "Studio" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Administration" })).not.toBeInTheDocument();
  });

  it("shows both links to administrators", async () => {
    fakeApi({
      "GET /api/me": { body: ADMIN },
      "GET /api/studio/courses": { body: page([]) },
    });
    renderApp("/studio");
    expect(await screen.findByRole("link", { name: "Studio" })).toBeVisible();
    expect(screen.getByRole("link", { name: "Administration" })).toBeVisible();
    expect(await screen.findByText(/pas encore de cours/)).toBeVisible();
  });
});

describe("studio home", () => {
  it("creates a draft course and opens its editor", async () => {
    const { calls } = authorApi({
      "GET /api/studio/courses": { body: page([]) },
      "POST /api/studio/courses": { status: 201, body: studioCourse() },
    });
    const { router } = renderApp("/studio");
    await userEvent.click(await screen.findByRole("button", { name: "Nouveau cours" }));
    await userEvent.type(screen.getByLabelText("Titre"), "Les bases de Python");
    await userEvent.type(screen.getByLabelText("Thème"), "Programmation");
    await userEvent.click(screen.getByRole("button", { name: "Créer le cours" }));
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/studio/cours/c1");
    });
    const created = calls.find((call) => call.method === "POST");
    expect(created?.body).toMatchObject({ title: "Les bases de Python", level: "beginner" });
    expect(
      await screen.findByRole("heading", { level: 1, name: /Les bases de Python/ }),
    ).toBeVisible();
  });
});

describe("course editor", () => {
  it("shows the publication refusal in French", async () => {
    authorApi({
      "PUT /api/studio/courses/c1/status": {
        status: 422,
        body: { detail: "La leçon « Démonstration » n’a pas de fichier.", code: "media_missing" },
      },
    });
    renderApp("/studio/cours/c1");
    expect(await screen.findByText(/fichier manquant/)).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Publier" }));
    expect(await screen.findByText("La leçon « Démonstration » n’a pas de fichier.")).toBeVisible();
  });

  it("reorders lessons and adds a module", async () => {
    const swapped = studioCourse();
    const { calls } = authorApi({
      "PUT /api/studio/modules/m1/lessons/order": { body: swapped },
      "POST /api/studio/courses/c1/modules": { status: 201, body: swapped },
    });
    renderApp("/studio/cours/c1");
    await userEvent.click(
      await screen.findByRole("button", { name: "Descendre la leçon Installer Python" }),
    );
    await waitFor(() => {
      expect(calls.find((call) => call.path.endsWith("/lessons/order"))?.body).toEqual({
        ids: ["l2", "l1"],
      });
    });
    expect(screen.getByRole("button", { name: "Monter la leçon Installer Python" })).toBeDisabled();

    await userEvent.type(screen.getByLabelText("Nouveau module"), "Projets");
    await userEvent.click(screen.getByRole("button", { name: "Ajouter le module" }));
    await waitFor(() => {
      expect(
        calls.find((call) => call.path.endsWith("/modules") && call.method === "POST")?.body,
      ).toEqual({ title: "Projets" });
    });
  });

  it("hides deletions once the course has been published", async () => {
    authorApi({
      "GET /api/studio/courses/c1": {
        body: studioCourse({ status: "published", structure_deletable: false }),
      },
    });
    renderApp("/studio/cours/c1");
    expect(await screen.findByText(/plus supprimés/)).toBeVisible();
    expect(screen.queryByRole("button", { name: /Supprimer/ })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Archiver" })).toBeVisible();
  });

  it("edits a text lesson with a Markdown preview", async () => {
    const { calls } = authorApi({ "PATCH /api/studio/lessons/l1": { body: studioCourse() } });
    renderApp("/studio/cours/c1?lecon=l1");
    const body = await screen.findByLabelText("Texte de la leçon (Markdown)");
    await userEvent.clear(body);
    await userEvent.type(body, "## Objectif");
    await userEvent.click(screen.getByRole("button", { name: "Aperçu" }));
    expect(await screen.findByRole("heading", { name: "Objectif" })).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer la leçon" }));
    expect(await screen.findByText("Leçon enregistrée.")).toBeVisible();
    expect(calls.find((call) => call.method === "PATCH")?.body).toEqual({
      title: "Installer Python",
      body: "## Objectif",
      estimated_minutes: 10,
    });
  });
});

/** A stand-in for XMLHttpRequest: reports progress then succeeds. */
class FakeUpload {
  static sent: { url: string; fields: string[] }[] = [];
  upload: { onprogress: ((event: ProgressEvent) => void) | null } = { onprogress: null };
  status = 0;
  onload: (() => void) | null = null;
  onerror: (() => void) | null = null;
  onabort: (() => void) | null = null;
  private url = "";
  open(_method: string, url: string) {
    this.url = url;
  }
  abort() {
    this.onabort?.();
  }
  send(form: FormData) {
    FakeUpload.sent.push({ url: this.url, fields: [...form.keys()] });
    setTimeout(() => {
      this.upload.onprogress?.({ lengthComputable: true, loaded: 50, total: 100 } as ProgressEvent);
      setTimeout(() => {
        this.status = 204;
        this.onload?.();
      }, 10);
    }, 10);
  }
}

describe("file upload", () => {
  it("sends the file to storage then has the API verify it", async () => {
    vi.stubGlobal("XMLHttpRequest", FakeUpload);
    const withFile = studioCourse();
    const video = withFile.modules[0]?.lessons[1];
    if (video) video.media = VIDEO_MEDIA;
    const { calls } = authorApi({
      "POST /api/studio/lessons/l2/media/uploads": {
        status: 201,
        body: {
          asset_id: "a1",
          upload_url: "http://localhost:9000/lms-media",
          fields: { key: "lessons/l2/a1", policy: "p" },
          expires_at: "2026-12-23T12:00:00Z",
        },
      },
      "POST /api/studio/media/a1/complete": { body: withFile },
    });
    renderApp("/studio/cours/c1?lecon=l2");
    const input = await screen.findByLabelText("Choisir un fichier");
    await userEvent.upload(input, new File(["mp4"], "demo.mp4", { type: "video/mp4" }));
    expect(await screen.findByText("Fichier envoyé et vérifié.")).toBeVisible();
    expect(FakeUpload.sent.at(-1)).toEqual({
      url: "http://localhost:9000/lms-media",
      fields: ["key", "policy", "file"], // the file comes last, as S3 requires
    });
    expect(calls.find((call) => call.path.endsWith("/uploads"))?.body).toMatchObject({
      filename: "demo.mp4",
      content_type: "video/mp4",
    });
    expect(screen.getByText(VIDEO_MEDIA.original_filename)).toBeVisible();
  });
});

describe("quiz editor", () => {
  const quiz: StudioQuiz = {
    lesson_id: "l3",
    pass_percent: 70,
    attempt_count: 2,
    questions: [
      {
        id: "q1",
        prompt: "Quel mot-clé définit une fonction ?",
        explanation: "",
        multiple: false,
        options: [
          { id: "o1", text: "def", correct: true },
          { id: "o2", text: "func", correct: false },
        ],
      },
    ],
  };
  const withQuiz = () => {
    const course = studioCourse();
    course.modules[1]?.lessons.push(
      studioLesson({ id: "l3", title: "Vérifier ses acquis", kind: "quiz", body: "" }),
    );
    return course;
  };

  it("keeps one right answer for a single choice and saves the whole quiz", async () => {
    const { calls } = authorApi({
      "GET /api/studio/courses/c1": { body: withQuiz() },
      "GET /api/studio/lessons/l3/quiz": { body: quiz },
      "PUT /api/studio/lessons/l3/quiz": (call) => ({
        body: { ...quiz, ...(call.body as object) },
      }),
    });
    renderApp("/studio/cours/c1?lecon=l3");
    expect(await screen.findByText(/2 tentatives déjà enregistrées/)).toBeVisible();
    await userEvent.click(screen.getByLabelText("Réponse 2 correcte"));
    expect(screen.getByLabelText("Réponse 1 correcte")).not.toBeChecked();
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer le quiz" }));
    expect(await screen.findByText("Quiz enregistré.")).toBeVisible();
    expect(calls.find((call) => call.method === "PUT")?.body).toEqual({
      pass_percent: 70,
      questions: [
        {
          prompt: "Quel mot-clé définit une fonction ?",
          explanation: "",
          multiple: false,
          options: [
            { text: "def", correct: false },
            { text: "func", correct: true },
          ],
        },
      ],
    });
  });

  it("says which question and answer to fix", async () => {
    authorApi({
      "GET /api/studio/courses/c1": { body: withQuiz() },
      "GET /api/studio/lessons/l3/quiz": { body: { ...quiz, questions: [] } },
      "PUT /api/studio/lessons/l3/quiz": {
        status: 422,
        body: {
          detail: "Certaines données envoyées sont invalides.",
          code: "validation_error",
          errors: [
            {
              location: "body",
              field: "questions.0.prompt",
              message: "Ce champ ne peut pas être vide.",
              type: "string_too_short",
            },
            {
              location: "body",
              field: "questions.0.options.1.text",
              message: "Ce champ ne peut pas être vide.",
              type: "string_too_short",
            },
          ],
        },
      },
    });
    renderApp("/studio/cours/c1?lecon=l3");
    expect(await screen.findByText(/sans question ne peut pas être publié/)).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Ajouter une question" }));
    await userEvent.click(screen.getByLabelText("Réponse 1 correcte"));
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer le quiz" }));
    expect(
      await screen.findByText("Question 1, énoncé : Ce champ ne peut pas être vide."),
    ).toBeVisible();
    expect(
      screen.getByText("Question 1, réponse 2, texte : Ce champ ne peut pas être vide."),
    ).toBeVisible();
  });
});

describe("taking a quiz", () => {
  const view: QuizView = {
    pass_percent: 50,
    attempts: 0,
    best_percent: null,
    passed: false,
    questions: [
      {
        id: "q1",
        prompt: "Quel mot-clé définit une fonction ?",
        multiple: false,
        options: [
          { id: "o1", text: "def" },
          { id: "o2", text: "func" },
        ],
      },
      {
        id: "q2",
        prompt: "Quels types sont des nombres ?",
        multiple: true,
        options: [
          { id: "o3", text: "int" },
          { id: "o4", text: "float" },
          { id: "o5", text: "str" },
        ],
      },
    ],
  };
  const result = (recorded: boolean): QuizResult => ({
    score: 1,
    max_score: 2,
    percent: 50,
    pass_percent: 50,
    passed: true,
    recorded,
    attempts: recorded ? 1 : 0,
    best_percent: recorded ? 50 : null,
    course_progress: null,
    questions: [
      {
        question_id: "q1",
        correct: true,
        selected: ["o1"],
        correct_options: ["o1"],
        explanation: "",
      },
      {
        question_id: "q2",
        correct: false,
        selected: ["o3"],
        correct_options: ["o3", "o4"],
        explanation: "float est aussi un nombre.",
      },
    ],
  });
  const quizLesson = (completed: boolean | null) =>
    lesson({
      id: "l3",
      title: "Vérifier ses acquis",
      kind: "quiz",
      body: "",
      completed,
      quiz: view,
    });

  it("grades the answers, explains, and completes the lesson", async () => {
    const { calls } = fakeApi({
      "GET /api/me": { body: LEA },
      "GET /api/auth/csrf": CSRF,
      "GET /api/lessons/l3": { body: quizLesson(false) },
      "GET /api/courses/slug/les-bases-de-python": { body: detail({ enrolled: true }) },
      "POST /api/lessons/l3/quiz/attempts": { status: 201, body: result(true) },
    });
    renderApp("/lecons/l3");
    expect(await screen.findByText("Réussissez le quiz pour terminer la leçon.")).toBeVisible();
    expect(
      screen.queryByRole("button", { name: "Marquer comme terminée" }),
    ).not.toBeInTheDocument();
    expect(screen.getByText("2 questions sans réponse")).toBeVisible();

    await userEvent.click(screen.getByLabelText("def"));
    await userEvent.click(screen.getByLabelText("int"));
    await userEvent.click(screen.getByRole("button", { name: "Valider mes réponses" }));

    expect(await screen.findByText("1 / 2 · 50 %")).toBeVisible();
    expect(screen.getByText("Quiz réussi : la leçon est terminée.")).toBeVisible();
    expect(screen.getByText(/float est aussi un nombre/)).toBeVisible();
    expect(await screen.findByText("✓ Leçon terminée")).toBeVisible();
    expect(calls.find((call) => call.method === "POST")?.body).toEqual({
      answers: [
        { question_id: "q1", option_ids: ["o1"] },
        { question_id: "q2", option_ids: ["o3"] },
      ],
    });
    await userEvent.click(screen.getByRole("button", { name: "Nouvelle tentative" }));
    expect(screen.getByLabelText("def")).not.toBeChecked();
  });

  it("tells an author their try is not recorded", async () => {
    fakeApi({
      "GET /api/me": { body: CLAIRE },
      "GET /api/auth/csrf": CSRF,
      "GET /api/lessons/l3": { body: quizLesson(null) },
      "GET /api/courses/slug/les-bases-de-python": { body: detail({ canEdit: true }) },
      "POST /api/lessons/l3/quiz/attempts": { body: result(false) },
    });
    renderApp("/lecons/l3");
    await userEvent.click(await screen.findByLabelText("def"));
    await userEvent.click(screen.getByRole("button", { name: "Valider mes réponses" }));
    expect(await screen.findByText(/ce résultat n’est pas enregistré/)).toBeVisible();
  });
});

describe("statistics", () => {
  it("shows the indicators, the lesson table and the heat map", async () => {
    const analytics: CourseAnalytics = {
      course_id: "c1",
      title: "Les bases de Python",
      enrolled: 12,
      completed: 3,
      completion_rate: 25,
      average_progress: 48,
      active_learners_7_days: 5,
      active_learners_30_days: 9,
      favorites: 4,
      lessons: [
        {
          id: "l2",
          title: "Démonstration",
          kind: "video",
          order: 2,
          viewers: 10,
          completions: 6,
          completion_rate: 50,
          average_watched_percent: 72,
          useful: 3,
          not_useful: 1,
        },
      ],
    };
    authorApi({
      "GET /api/analytics/courses/c1": { body: analytics },
      "GET /api/analytics/lessons/l2/heatmap": {
        body: {
          lesson_id: "l2",
          duration_seconds: 100,
          bucket_seconds: 25,
          learners: 4,
          counts: [4, 4, 1, 1],
        },
      },
    });
    renderApp("/studio/cours/c1/statistiques");
    expect(await screen.findByText("3 (25 %)")).toBeVisible();
    const row = screen.getByRole("row", { name: /Démonstration/ });
    expect(within(row).getByText("72 %")).toBeVisible();
    expect(
      await screen.findByText(/moins de la moitié des spectateurs à partir de 0:50/),
    ).toBeVisible();
    expect(screen.getByRole("link", { name: /Exporter les événements/ })).toHaveAttribute(
      "href",
      "/api/analytics/events.csv?course_id=c1",
    );
  });
});

describe("administration", () => {
  const user = (overrides: Partial<AdminUser>): AdminUser => ({
    ...LEA,
    interests: ["python"],
    is_active: true,
    updated_at: "2026-12-01T10:00:00Z",
    ...overrides,
  });

  it("flags searches that never find anything", async () => {
    fakeApi({
      "GET /api/me": { body: ADMIN },
      "GET /api/analytics/overview": {
        body: {
          users: 40,
          published_courses: 6,
          enrollments: 80,
          completed_enrollments: 12,
          active_users_7_days: 15,
          daily_activity: [{ day: "2026-12-22", active_users: 7, events: 120 }],
          top_searches: [
            { query: "python", count: 9, without_results: 0 },
            { query: "rust", count: 4, without_results: 4 },
          ],
        },
      },
    });
    renderApp("/admin");
    expect(await screen.findByText("Cours publiés")).toBeVisible();
    expect(screen.getByRole("img", { name: "Utilisateurs actifs par jour" })).toBeInTheDocument();
    const rust = screen.getByRole("row", { name: /rust/ });
    expect(within(rust).getByText(/jamais de résultat/)).toBeVisible();
  });

  it("changes a role and keeps the admin's own account safe", async () => {
    const { calls } = fakeApi({
      "GET /api/me": { body: ADMIN },
      "GET /api/auth/csrf": CSRF,
      "GET /api/admin/users": {
        body: page([
          user({ id: ADMIN.id, display_name: ADMIN.display_name, role: "admin" }),
          user({}),
        ]),
      },
      [`PATCH /api/admin/users/${LEA.id}`]: { body: user({ role: "instructor" }) },
    });
    renderApp("/admin/utilisateurs?role=");
    expect(await screen.findByText("2 comptes")).toBeVisible();
    expect(screen.getByLabelText(`Rôle de ${ADMIN.display_name}`)).toBeDisabled();
    await userEvent.selectOptions(
      screen.getByLabelText(`Rôle de ${LEA.display_name}`),
      "instructor",
    );
    await waitFor(() => {
      expect(calls.find((call) => call.method === "PATCH")?.body).toEqual({ role: "instructor" });
    });
    await userEvent.type(screen.getByLabelText("Nom ou e-mail"), "léa");
    await userEvent.click(screen.getByRole("button", { name: "Rechercher" }));
    await waitFor(() => {
      expect(calls.some((call) => call.path.includes("q=l%C3%A9a"))).toBe(true);
    });
  });
});
