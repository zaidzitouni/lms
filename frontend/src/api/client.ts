/**
 * The single gateway between the React app and the FastAPI backend.
 *
 * Every request goes through `request()` below, which takes care of:
 *
 * - **Cookies.** The session lives in an HttpOnly cookie that JavaScript
 *   cannot read. The browser attaches it automatically because pages and API
 *   share one origin (Vite forwards `/api` to FastAPI in development).
 * - **CSRF.** Requests that change something (POST, PUT, PATCH, DELETE) must
 *   repeat the value of the readable `lms_csrf` cookie in the `X-CSRF-Token`
 *   header ("double submit", Part 3 of the report). A hostile site can make
 *   the browser *send* our cookies, but cannot *read* them to copy the value.
 * - **Errors.** The backend always answers errors as
 *   `{ detail, code, errors? }` with French messages. They become an
 *   `ApiError`, which pages display as they are.
 */

export const CSRF_COOKIE = "lms_csrf";
export const CSRF_HEADER = "X-CSRF-Token";
const API_PREFIX = "/api";

/** One invalid field, as sent by the backend with a 422 response. */
export interface FieldError {
  location: string;
  field: string;
  message: string;
  type: string;
}

export class ApiError extends Error {
  readonly status: number;
  /** Stable machine-readable code, e.g. `invalid_credentials`. */
  readonly code: string;
  readonly fieldErrors: FieldError[];

  constructor(status: number, code: string, message: string, fieldErrors: FieldError[] = []) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.fieldErrors = fieldErrors;
  }
}

export const NETWORK_ERROR_MESSAGE =
  "Impossible de joindre le serveur. Vérifiez votre connexion puis réessayez.";
export const SERVER_ERROR_MESSAGE =
  "Le serveur ne répond pas correctement. Réessayez dans quelques instants.";

type Method = "GET" | "POST" | "PUT" | "PATCH" | "DELETE";

interface RequestOptions {
  body?: unknown;
  signal?: AbortSignal;
  /**
   * Let the request finish even if the page is being closed. Used for the
   * last report of the video player when the learner leaves the page.
   */
  keepalive?: boolean;
}

export function readCookie(name: string): string | null {
  for (const part of document.cookie.split(";")) {
    const [key, ...rest] = part.trim().split("=");
    if (key === name) return decodeURIComponent(rest.join("="));
  }
  return null;
}

// Several requests may start at once before any CSRF cookie exists: share a
// single token request between them instead of firing one each.
let pendingToken: Promise<string> | null = null;

async function fetchCsrfToken(): Promise<string> {
  pendingToken ??= send("GET", "/auth/csrf", {})
    .then((data) => (data as { csrf_token: string }).csrf_token)
    .finally(() => {
      pendingToken = null;
    });
  return pendingToken;
}

async function csrfToken(): Promise<string> {
  return readCookie(CSRF_COOKIE) ?? (await fetchCsrfToken());
}

async function send(
  method: Method,
  path: string,
  { body, signal, keepalive }: RequestOptions,
  token?: string,
): Promise<unknown> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (token !== undefined) headers[CSRF_HEADER] = token;

  let response: Response;
  try {
    response = await fetch(API_PREFIX + path, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      credentials: "same-origin",
      signal,
      keepalive,
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new ApiError(0, "network_error", NETWORK_ERROR_MESSAGE);
  }

  if (response.status === 204) return undefined;
  const data: unknown = await response.json().catch(() => null);
  if (response.ok) return data;
  throw toApiError(response.status, data);
}

function toApiError(status: number, data: unknown): ApiError {
  if (data !== null && typeof data === "object" && "detail" in data && "code" in data) {
    const { detail, code, errors } = data as { detail: unknown; code: unknown; errors?: unknown };
    if (typeof detail === "string" && typeof code === "string") {
      return new ApiError(
        status,
        code,
        detail,
        Array.isArray(errors) ? (errors as FieldError[]) : [],
      );
    }
  }
  // Not one of our error bodies: typically the Vite proxy answering 502
  // because the API is not running.
  return new ApiError(status, "server_error", SERVER_ERROR_MESSAGE);
}

async function request(method: Method, path: string, options: RequestOptions = {}) {
  if (method === "GET") return send(method, path, options);
  try {
    return await send(method, path, options, await csrfToken());
  } catch (error) {
    // The token may have been rotated by another tab (login, logout).
    // Fetch a fresh one and try exactly once more.
    if (error instanceof ApiError && error.code === "csrf_failed") {
      return send(method, path, options, await fetchCsrfToken());
    }
    throw error;
  }
}

/**
 * Typed shortcuts. The type parameter states what the endpoint returns; it is
 * a promise made by the backend's schema, not something checked at run time.
 */
export const api = {
  get: <T>(path: string, signal?: AbortSignal) => request("GET", path, { signal }) as Promise<T>,
  post: <T>(path: string, body?: unknown, options: { keepalive?: boolean } = {}) =>
    request("POST", path, { body, ...options }) as Promise<T>,
  put: <T>(path: string, body?: unknown) => request("PUT", path, { body }) as Promise<T>,
  patch: <T>(path: string, body?: unknown) => request("PATCH", path, { body }) as Promise<T>,
  delete: <T = undefined>(path: string, body?: unknown) =>
    request("DELETE", path, { body }) as Promise<T>,
};
