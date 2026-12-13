import { MutationCache, QueryCache, QueryClient } from "@tanstack/react-query";

import { ApiError } from "@/api/client";

/** Cache key of the logged-in user (see `auth/session.ts`). */
export const CURRENT_USER_KEY = ["current-user"] as const;

/**
 * Retry only what may succeed on a second attempt: network failures and
 * server errors. A 4xx answer (not found, forbidden, invalid) will not
 * change by asking again.
 */
function shouldRetry(failureCount: number, error: Error): boolean {
  if (error instanceof ApiError && error.status >= 400 && error.status < 500) return false;
  return failureCount < 2;
}

export function createQueryClient(): QueryClient {
  // Defined first so the cache callbacks below can reach it.
  const client: QueryClient = new QueryClient({
    queryCache: new QueryCache({ onError: forgetUserOnExpiredSession }),
    mutationCache: new MutationCache({ onError: forgetUserOnExpiredSession }),
    defaultOptions: {
      queries: { retry: shouldRetry, staleTime: 30_000 },
      mutations: { retry: false },
    },
  });

  // Any request answered 401 means the session cookie is gone or expired
  // (logged out elsewhere, password changed on another device...). Forget
  // the user everywhere at once: the header switches to "Se connecter" and
  // protected pages redirect to the login page.
  function forgetUserOnExpiredSession(error: Error): void {
    if (error instanceof ApiError && error.status === 401) {
      client.setQueryData(CURRENT_USER_KEY, null);
    }
  }

  return client;
}
