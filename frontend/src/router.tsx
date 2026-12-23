/**
 * The map of the application: which component renders at which address.
 * Addresses are in French (they are visible to users); code stays in English.
 */

import type { RouteObject } from "react-router";

import { RequireAuth, RequireGuest } from "@/auth/guards";
import { Layout } from "@/components/layout/Layout";
import { AccountPage } from "@/pages/AccountPage";
import { CataloguePage } from "@/pages/CataloguePage";
import { CoursePage } from "@/pages/CoursePage";
import { NotFoundPage, RouteErrorPage } from "@/pages/ErrorPages";
import { ForgotPasswordPage } from "@/pages/ForgotPasswordPage";
import { HomePage } from "@/pages/HomePage";
import { LessonPage } from "@/pages/LessonPage";
import { LoginPage } from "@/pages/LoginPage";
import { MyCoursesPage } from "@/pages/MyCoursesPage";
import { RegisterPage } from "@/pages/RegisterPage";
import {
  AdminDashboardPage,
  AdminAlgorithmsPage,
  AdminUsersPage,
  CourseEditorPage,
  CourseStatsPage,
  Restricted,
  StudioHomePage,
} from "@/pages/restrictedPages";
import { ResetPasswordPage } from "@/pages/ResetPasswordPage";

const AUTHORS = ["instructor", "admin"] as const;
const ADMINS = ["admin"] as const;

export const routes: RouteObject[] = [
  {
    // A "layout route": no path of its own; it draws the header and footer
    // and renders the matching child where it places <Outlet />.
    element: <Layout />,
    errorElement: <RouteErrorPage />,
    children: [
      { index: true, element: <HomePage /> },
      // Public: visitors can discover courses before creating an account.
      { path: "cours", element: <CataloguePage /> },
      { path: "cours/:slug", element: <CoursePage /> },
      {
        path: "lecons/:lessonId",
        element: (
          <RequireAuth>
            <LessonPage />
          </RequireAuth>
        ),
      },
      {
        path: "mes-cours",
        element: (
          <RequireAuth>
            <MyCoursesPage />
          </RequireAuth>
        ),
      },
      {
        path: "connexion",
        element: (
          <RequireGuest>
            <LoginPage />
          </RequireGuest>
        ),
      },
      {
        path: "inscription",
        element: (
          <RequireGuest>
            <RegisterPage />
          </RequireGuest>
        ),
      },
      { path: "mot-de-passe-oublie", element: <ForgotPasswordPage /> },
      // Must match RESET_PASSWORD_PATH in backend/app/services/notifications.py
      { path: "reinitialiser-mot-de-passe", element: <ResetPasswordPage /> },
      {
        path: "mon-compte",
        element: (
          <RequireAuth>
            <AccountPage />
          </RequireAuth>
        ),
      },
      // Studio: instructors author their courses, administrators all of them.
      {
        path: "studio",
        element: (
          <Restricted roles={AUTHORS}>
            <StudioHomePage />
          </Restricted>
        ),
      },
      {
        path: "studio/cours/:courseId",
        element: (
          <Restricted roles={AUTHORS}>
            <CourseEditorPage />
          </Restricted>
        ),
      },
      {
        path: "studio/cours/:courseId/statistiques",
        element: (
          <Restricted roles={AUTHORS}>
            <CourseStatsPage />
          </Restricted>
        ),
      },
      {
        path: "admin",
        element: (
          <Restricted roles={ADMINS}>
            <AdminDashboardPage />
          </Restricted>
        ),
      },
      {
        path: "admin/algorithmes",
        element: (
          <Restricted roles={ADMINS}>
            <AdminAlgorithmsPage />
          </Restricted>
        ),
      },
      {
        path: "admin/utilisateurs",
        element: (
          <Restricted roles={ADMINS}>
            <AdminUsersPage />
          </Restricted>
        ),
      },
      { path: "*", element: <NotFoundPage /> },
    ],
  },
];
