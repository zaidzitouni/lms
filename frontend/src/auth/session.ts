/**
 * Who is logged in, available to every component.
 *
 * The answer to `GET /api/me` is kept in TanStack Query's cache under one key.
 * Any component calling `useCurrentUser()` reads that shared entry, and the
 * request is sent once, however many components ask. Logging in or out
 * simply *writes* the new answer into the cache, and every component that
 * reads it re-renders.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import * as account from "@/api/account";
import type { CurrentUser } from "@/api/types";
import { CURRENT_USER_KEY } from "@/lib/queryClient";
import { recommendationKeys } from "@/recommendations/queries";

export function useCurrentUser() {
  const query = useQuery({
    queryKey: CURRENT_USER_KEY,
    queryFn: ({ signal }) => account.fetchCurrentUser(signal),
    staleTime: 5 * 60_000,
  });
  return {
    /** `undefined` while the first answer is loading, `null` for a visitor. */
    user: query.data,
    isLoading: query.isPending,
    error: query.error,
  };
}

/** Store the user returned by login or registration as the new answer to `/me`. */
function useStartSession() {
  const queryClient = useQueryClient();
  return (user: CurrentUser) => {
    // Data cached for the previous visitor (e.g. "enrolled" flags in the
    // catalogue) is wrong for the new user: start from a clean cache.
    queryClient.removeQueries({
      predicate: (query) => query.queryKey[0] !== CURRENT_USER_KEY[0],
    });
    queryClient.setQueryData(CURRENT_USER_KEY, user);
  };
}

export function useLogin() {
  const startSession = useStartSession();
  return useMutation({ mutationFn: account.login, onSuccess: startSession });
}

export function useRegister() {
  const startSession = useStartSession();
  return useMutation({ mutationFn: account.register, onSuccess: startSession });
}

export function useLogout() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: account.logout,
    onSettled: () => {
      // Even if the request failed (server unreachable), forget everything
      // locally: the user asked to leave.
      queryClient.clear();
      queryClient.setQueryData(CURRENT_USER_KEY, null);
    },
  });
}

export function useUpdateProfile() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: account.updateProfile,
    onSuccess: (user) => {
      queryClient.setQueryData(CURRENT_USER_KEY, user);
      // New interests, new recommendations.
      return queryClient.invalidateQueries({ queryKey: recommendationKeys.all });
    },
  });
}

export function useChangePassword() {
  return useMutation({ mutationFn: account.changePassword });
}

export function useLogoutOtherDevices() {
  return useMutation({ mutationFn: account.logoutOtherDevices });
}
