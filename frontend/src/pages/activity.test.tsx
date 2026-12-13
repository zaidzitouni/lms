/** Step 7 in the interface: tracked video, resume, feedback, favourites, data rights. */

import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import type { WatchReport } from "@/api/types";
import { formatClock } from "@/lib/labels";
import { detail, lesson, mediaLink, myCourse, summary, VIDEO_MEDIA } from "@/test/fixtures";
import { fakeApi, LEA, renderApp, type RecordedCall } from "@/test/utils";

const CSRF = { body: { csrf_token: "t" }, cookies: { lms_csrf: "t" } };

/** jsdom has no media engine: give the element the state a browser would. */
function setVideoState(video: HTMLVideoElement, state: { time: number; paused: boolean }) {
  Object.defineProperty(video, "currentTime", {
    configurable: true,
    value: state.time,
    writable: true,
  });
  Object.defineProperty(video, "paused", { configurable: true, value: state.paused });
  Object.defineProperty(video, "duration", { configurable: true, value: 100 });
}

function videoLesson(overrides = {}) {
  return lesson({
    id: "l2",
    title: "Démonstration",
    kind: "video",
    body: "",
    media: VIDEO_MEDIA,
    duration_seconds: 100,
    estimated_minutes: null,
    ...overrides,
  });
}

function videoApi(watch: (call: RecordedCall) => { body: unknown }) {
  return fakeApi({
    "GET /api/me": { body: LEA },
    "GET /api/auth/csrf": CSRF,
    "GET /api/lessons/l2": {
      body: videoLesson({ watched_percent: 10, resume_position_seconds: 70 }),
    },
    "GET /api/lessons/l2/media": { body: mediaLink("http://localhost:9000/v.mp4?sig=1") },
    "GET /api/courses/slug/les-bases-de-python": { body: detail({ enrolled: true }) },
    "POST /api/lessons/l2/watch": watch,
  });
}

describe("tracked video", () => {
  it("resumes where the learner stopped and offers to restart", async () => {
    videoApi(() => ({ body: {} }));
    renderApp("/lecons/l2");
    const video = await screen.findByLabelText<HTMLVideoElement>("Vidéo : Démonstration");
    setVideoState(video, { time: 0, paused: true });
    fireEvent.loadedMetadata(video);
    expect(video.currentTime).toBe(70);
    expect(screen.getByText(/Reprise à 1:10/)).toBeVisible();
    expect(screen.getByText(/vue à 10 %/)).toBeVisible();

    await userEvent.click(screen.getByRole("button", { name: "Revoir depuis le début" }));
    expect(video.currentTime).toBe(0);
  });

  it("reports watched segments on pause and shows automatic completion", async () => {
    const reports: WatchReport[] = [];
    videoApi((call) => {
      reports.push(call.body as WatchReport);
      return {
        body: {
          watched_seconds: 92,
          duration_seconds: 100,
          watched_percent: 92,
          last_position_seconds: 12,
          completed: true,
          course_progress: {
            completed_lessons: 1,
            total_lessons: 3,
            percent: 33,
            completed_at: null,
          },
        },
      };
    });
    renderApp("/lecons/l2");
    const video = await screen.findByLabelText<HTMLVideoElement>("Vidéo : Démonstration");
    for (let time = 0; time <= 12; time += 0.25) {
      setVideoState(video, { time, paused: false });
      fireEvent.timeUpdate(video);
    }
    setVideoState(video, { time: 12, paused: true });
    fireEvent.pause(video);

    await waitFor(() => {
      expect(reports).toHaveLength(1);
    });
    expect(reports[0]).toMatchObject({ segments: [[0, 12]], position: 12, ended: false });
    expect(reports[0]?.session_id).toMatch(/^[0-9a-f-]{36}$/);
    expect(await screen.findByText("✓ Leçon terminée")).toBeVisible();
    expect(screen.getByText(/vue à 92 %/)).toBeVisible();
  });

  it("does not track an author's preview", async () => {
    const { calls } = fakeApi({
      "GET /api/me": { body: LEA },
      "GET /api/lessons/l2": { body: videoLesson({ completed: null }) },
      "GET /api/lessons/l2/media": { body: mediaLink("http://localhost:9000/v.mp4?sig=1") },
      "GET /api/courses/slug/les-bases-de-python": { body: detail({ canEdit: true }) },
    });
    renderApp("/lecons/l2");
    const video = await screen.findByLabelText<HTMLVideoElement>("Vidéo : Démonstration");
    setVideoState(video, { time: 5, paused: false });
    fireEvent.timeUpdate(video);
    setVideoState(video, { time: 9, paused: true });
    fireEvent.pause(video);
    await new Promise((resolve) => setTimeout(resolve, 20));
    expect(calls.some((call) => call.path.endsWith("/watch"))).toBe(false);
    expect(screen.queryByText(/Cette leçon vous a-t-elle été utile/)).toBeNull();
  });

  it("formats positions as a clock", () => {
    expect(formatClock(70)).toBe("1:10");
    expect(formatClock(3725)).toBe("1:02:05");
  });
});

describe("feedback", () => {
  it("answers, changes and withdraws", async () => {
    const bodies: unknown[] = [];
    fakeApi({
      "GET /api/me": { body: LEA },
      "GET /api/auth/csrf": CSRF,
      "GET /api/lessons/l1": { body: lesson() },
      "GET /api/courses/slug/les-bases-de-python": { body: detail({ enrolled: true }) },
      "PUT /api/lessons/l1/feedback": (call) => {
        bodies.push(call.body);
        return { body: call.body };
      },
    });
    renderApp("/lecons/l1");
    const yes = await screen.findByRole("button", { name: "👍 Oui" });
    expect(yes).toHaveAttribute("aria-pressed", "false");

    await userEvent.click(yes);
    expect(yes).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText(/Merci, votre avis/)).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "👎 Non" }));
    await userEvent.click(screen.getByRole("button", { name: "👎 Non" }));
    await waitFor(() => {
      expect(bodies).toEqual([{ useful: true }, { useful: false }, { useful: null }]);
    });
    expect(screen.getByRole("button", { name: "👎 Non" })).toHaveAttribute("aria-pressed", "false");
  });
});

describe("favourites", () => {
  it("toggles the star on the course page", async () => {
    let favorite = false;
    const { calls } = fakeApi({
      "GET /api/me": { body: LEA },
      "GET /api/auth/csrf": CSRF,
      "GET /api/courses/slug/les-bases-de-python": () => ({
        body: { ...detail({ enrolled: true }), favorite },
      }),
      "PUT /api/courses/c-python/favorite": () => {
        favorite = true;
        return { body: { favorite } };
      },
    });
    renderApp("/cours/les-bases-de-python");
    const star = await screen.findByRole("button", { name: /Ajouter aux favoris/ });
    expect(star).toHaveAttribute("aria-pressed", "false");
    await userEvent.click(star);
    expect(await screen.findByRole("button", { name: /Dans vos favoris/ })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(calls.some((call) => call.method === "PUT")).toBe(true);
  });

  it("is not offered to visitors", async () => {
    fakeApi({
      "GET /api/me": { status: 401, body: { detail: "x", code: "not_authenticated" } },
      "GET /api/courses/slug/les-bases-de-python": { body: detail() },
    });
    renderApp("/cours/les-bases-de-python");
    await screen.findByRole("heading", { level: 1 });
    expect(screen.queryByRole("button", { name: /favoris/ })).toBeNull();
  });

  it("are listed in my courses", async () => {
    fakeApi({
      "GET /api/me": { body: LEA },
      "GET /api/me/courses": { body: [myCourse(33)] },
      "GET /api/me/favorites": {
        body: [summary({ id: "c9", slug: "stats", title: "Statistiques", favorite: true })],
      },
    });
    renderApp("/mes-cours");
    expect(await screen.findByRole("heading", { name: "Mes favoris" })).toBeVisible();
    expect(screen.getByRole("link", { name: "Statistiques" })).toHaveAttribute(
      "href",
      "/cours/stats",
    );
  });
});

describe("my data", () => {
  it("offers the download and deletes the account after the password", async () => {
    let attempts = 0;
    fakeApi({
      "GET /api/me": { body: LEA },
      "GET /api/auth/csrf": CSRF,
      "DELETE /api/me": (call) => {
        attempts += 1;
        return (call.body as { password: string }).password === "Apprendre2026"
          ? { status: 204 }
          : {
              status: 422,
              body: { detail: "Le mot de passe actuel est incorrect.", code: "wrong_password" },
            };
      },
    });
    const { router } = renderApp("/mon-compte");
    expect(await screen.findByRole("link", { name: "Télécharger mes données" })).toHaveAttribute(
      "href",
      "/api/me/export",
    );

    await userEvent.click(screen.getByRole("button", { name: "Supprimer mon compte…" }));
    await userEvent.type(screen.getByLabelText("Mot de passe, pour confirmer"), "faux");
    await userEvent.click(
      screen.getByRole("button", { name: "Supprimer définitivement mon compte" }),
    );
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Le mot de passe actuel est incorrect.",
    );

    await userEvent.type(screen.getByLabelText("Mot de passe, pour confirmer"), "Apprendre2026");
    await userEvent.click(
      screen.getByRole("button", { name: "Supprimer définitivement mon compte" }),
    );
    expect(await screen.findByText("Votre compte et vos données ont été supprimés.")).toBeVisible();
    expect(router.state.location.pathname).toBe("/connexion");
    expect(attempts).toBe(2);
  });
});
