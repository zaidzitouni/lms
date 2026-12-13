/**
 * Test helpers: a fake backend for `fetch` and a way to render the whole app
 * (router, query cache, layout) at a given address.
 */

import { QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { StrictMode } from "react";
import { createMemoryRouter } from "react-router";
import { RouterProvider } from "react-router/dom";
import { vi } from "vitest";

import { createQueryClient } from "@/lib/queryClient";
import { routes } from "@/router";

export interface FakeResponse {
  status?: number;
  body?: unknown;
  /** Cookies the "server" sets, e.g. `{ lms_csrf: "abc" }`. */
  cookies?: Record<string, string>;
}

type Handler = FakeResponse | ((call: RecordedCall) => FakeResponse);

export interface RecordedCall {
  method: string;
  /** Path with its query string, e.g. "/api/courses?q=python". */
  path: string;
  headers: Record<string, string>;
  body: unknown;
}

/**
 * Replace `fetch` with a fake API. Keys are "METHOD /api/path"; a handler
 * is a response or a function of the request. Unknown routes answer 404.
 */
export function fakeApi(handlers: Record<string, Handler>) {
  const calls: RecordedCall[] = [];
  const fetchMock = vi.fn((input: RequestInfo | URL, init: RequestInit = {}) => {
    const path = input instanceof Request ? input.url : String(input);
    const method = init.method ?? "GET";
    const call: RecordedCall = {
      method,
      path,
      headers: (init.headers ?? {}) as Record<string, string>,
      body: typeof init.body === "string" ? JSON.parse(init.body) : undefined,
    };
    calls.push(call);
    // Exact match first ("GET /api/courses?q=x"), then without the query string.
    const handler =
      handlers[`${method} ${path}`] ?? handlers[`${method} ${path.split("?")[0] ?? path}`];
    const answer: FakeResponse =
      handler === undefined
        ? { status: 404, body: { detail: "Introuvable.", code: "not_found" } }
        : typeof handler === "function"
          ? handler(call)
          : handler;
    for (const [name, value] of Object.entries(answer.cookies ?? {})) {
      document.cookie = `${name}=${value}; path=/`;
    }
    const status = answer.status ?? 200;
    return Promise.resolve(
      new Response(status === 204 ? null : JSON.stringify(answer.body ?? null), {
        status,
        headers: { "Content-Type": "application/json" },
      }),
    );
  });
  vi.stubGlobal("fetch", fetchMock);
  return { calls, fetchMock };
}

export const ANONYMOUS: FakeResponse = {
  status: 401,
  body: { detail: "Vous devez être connecté.", code: "not_authenticated" },
};

export const LEA = {
  id: "8d2c0c1e-0000-4000-8000-000000000001",
  display_name: "Léa Martin",
  email: "lea@example.com",
  role: "learner",
  level: "beginner",
  interests: ["python"],
  created_at: "2026-11-02T09:00:00Z",
  last_login_at: null,
} as const;

/** Render the application as if the browser had opened `path`. */
export function renderApp(path: string) {
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  const queryClient = createQueryClient();
  queryClient.setDefaultOptions({ queries: { retry: false, staleTime: 30_000 } });
  // StrictMode as in main.tsx: effects run twice, exposing the same bugs.
  const view = render(
    <StrictMode>
      <QueryClientProvider client={queryClient}>
        <RouterProvider router={router} />
      </QueryClientProvider>
    </StrictMode>,
  );
  return { ...view, router, queryClient };
}
