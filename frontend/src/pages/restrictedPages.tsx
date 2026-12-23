import { lazy, Suspense, type ReactNode } from "react";

import type { UserRole } from "@/api/types";
import { RequireAuth } from "@/auth/guards";
import { Loading } from "@/components/ui/Loading";

/*
 * Studio and administration pages are loaded on demand: most visitors are
 * learners and never download their code. `lazy` wants a default export,
 * hence the small `.then` that picks the named one.
 */
export const StudioHomePage = lazy(() =>
  import("@/pages/studio/StudioHomePage").then((m) => ({ default: m.StudioHomePage })),
);
export const CourseEditorPage = lazy(() =>
  import("@/pages/studio/CourseEditorPage").then((m) => ({ default: m.CourseEditorPage })),
);
export const CourseStatsPage = lazy(() =>
  import("@/pages/studio/CourseStatsPage").then((m) => ({ default: m.CourseStatsPage })),
);
export const AdminDashboardPage = lazy(() =>
  import("@/pages/admin/AdminDashboardPage").then((m) => ({ default: m.AdminDashboardPage })),
);
export const AdminAlgorithmsPage = lazy(() =>
  import("@/pages/admin/AdminAlgorithmsPage").then((m) => ({ default: m.AdminAlgorithmsPage })),
);
export const AdminUsersPage = lazy(() =>
  import("@/pages/admin/AdminUsersPage").then((m) => ({ default: m.AdminUsersPage })),
);

/** A role-restricted page, shown with a spinner while its code downloads. */
export function Restricted({
  roles,
  children,
}: {
  roles: readonly UserRole[];
  children: ReactNode;
}) {
  return (
    <RequireAuth roles={roles}>
      <Suspense fallback={<Loading />}>{children}</Suspense>
    </RequireAuth>
  );
}
