import { describe, expect, it } from "vitest";

import { fakeApi } from "@/test/utils";

import { api, ApiError, NETWORK_ERROR_MESSAGE, SERVER_ERROR_MESSAGE } from "./client";

describe("api client", () => {
  it("sends GET requests without a CSRF header", async () => {
    const { calls } = fakeApi({ "GET /api/me": { body: { id: "1" } } });
    await expect(api.get("/me")).resolves.toEqual({ id: "1" });
    expect(calls[0]?.headers["X-CSRF-Token"]).toBeUndefined();
  });

  it("fetches a CSRF token once, then repeats the cookie in the header", async () => {
    const { calls } = fakeApi({
      "GET /api/auth/csrf": { body: { csrf_token: "tok1" }, cookies: { lms_csrf: "tok1" } },
      "POST /api/auth/logout": { status: 204 },
    });
    await api.post("/auth/logout");
    await api.post("/auth/logout");
    expect(calls.map((call) => `${call.method} ${call.path}`)).toEqual([
      "GET /api/auth/csrf",
      "POST /api/auth/logout",
      "POST /api/auth/logout",
    ]);
    expect(calls[1]?.headers["X-CSRF-Token"]).toBe("tok1");
    expect(calls[2]?.headers["X-CSRF-Token"]).toBe("tok1");
  });

  it("shares one token request between simultaneous calls", async () => {
    const { calls } = fakeApi({
      "GET /api/auth/csrf": { body: { csrf_token: "t" }, cookies: { lms_csrf: "t" } },
      "PUT /api/x": { body: {} },
    });
    await Promise.all([api.put("/x"), api.put("/x"), api.put("/x")]);
    expect(calls.filter((call) => call.path === "/api/auth/csrf")).toHaveLength(1);
  });

  it("retries once with a fresh token when the server rotated it", async () => {
    document.cookie = "lms_csrf=stale; path=/";
    let attempts = 0;
    const { calls } = fakeApi({
      "GET /api/auth/csrf": { body: { csrf_token: "fresh" }, cookies: { lms_csrf: "fresh" } },
      "PATCH /api/me": (call) => {
        attempts += 1;
        return call.headers["X-CSRF-Token"] === "fresh"
          ? { body: { ok: true } }
          : { status: 403, body: { detail: "Requête refusée.", code: "csrf_failed" } };
      },
    });
    await expect(api.patch("/me", { display_name: "L" })).resolves.toEqual({ ok: true });
    expect(attempts).toBe(2);
    expect(calls[0]?.headers["X-CSRF-Token"]).toBe("stale");
  });

  it("turns error bodies into ApiError with French messages and field errors", async () => {
    fakeApi({
      "POST /api/auth/register": {
        status: 422,
        body: {
          detail: "Les données envoyées sont invalides.",
          code: "validation_error",
          errors: [
            {
              location: "body",
              field: "password",
              message: "Doit contenir au moins 10 caractères.",
              type: "string_too_short",
            },
          ],
        },
      },
    });
    document.cookie = "lms_csrf=t; path=/";
    const error = await api.post("/auth/register", {}).catch((caught: unknown) => caught);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({
      status: 422,
      code: "validation_error",
      message: "Les données envoyées sont invalides.",
      fieldErrors: [{ field: "password", message: "Doit contenir au moins 10 caractères." }],
    });
  });

  it("explains an unreachable server in French", async () => {
    fakeApi({});
    globalThis.fetch = () => Promise.reject(new TypeError("Failed to fetch"));
    await expect(api.get("/me")).rejects.toMatchObject({
      status: 0,
      code: "network_error",
      message: NETWORK_ERROR_MESSAGE,
    });
  });

  it("explains a non-API error page (proxy 502) in French", async () => {
    globalThis.fetch = () => Promise.resolve(new Response("Bad Gateway", { status: 502 }));
    await expect(api.get("/me")).rejects.toMatchObject({
      status: 502,
      code: "server_error",
      message: SERVER_ERROR_MESSAGE,
    });
  });
});
