/**
 * Route guards: wrappers that decide whether a page may be shown.
 *
 * They improve the experience (no flash of a page the visitor cannot use)
 * but are *not* the security: the API checks the session and the role on
 * every request, whatever the browser shows.
 */

import type { ReactNode } from "react";
import { Navigate, useLocation, useSearchParams } from "react-router";

import type { UserRole } from "@/api/types";
import { Alert } from "@/components/ui/Alert";
import { Loading } from "@/components/ui/Loading";
import { loginPathFor, NEXT_PARAM, safeNextPath } from "@/lib/redirect";

import { useCurrentUser } from "./session";

/** Pages for logged-in users; visitors go to the login page and come back. */
export function RequireAuth({
  children,
  roles,
}: {
  children: ReactNode;
  roles?: readonly UserRole[];
}) {
  const { user, isLoading } = useCurrentUser();
  const location = useLocation();

  if (isLoading) return <Loading />;
  if (!user) {
    return <Navigate to={loginPathFor(location.pathname + location.search)} replace />;
  }
  if (roles && !roles.includes(user.role)) {
    return (
      <Alert tone="error" title="Accès refusé">
        <p>Votre compte ne permet pas d’accéder à cette page.</p>
      </Alert>
    );
  }
  return children;
}

/** Login and registration pages: a logged-in user goes where they were heading. */
export function RequireGuest({ children }: { children: ReactNode }) {
  const { user, isLoading } = useCurrentUser();
  const [params] = useSearchParams();

  if (isLoading) return <Loading />;
  if (user) return <Navigate to={safeNextPath(params.get(NEXT_PARAM))} replace />;
  return children;
}
