/**
 * The map of the application: which component renders at which address.
 * Addresses are in French (they are visible to users); code stays in English.
 */

import type { RouteObject } from "react-router";

import { RequireAuth, RequireGuest } from "@/auth/guards";
import { Layout } from "@/components/layout/Layout";
import { AccountPage } from "@/pages/AccountPage";
import { NotFoundPage, RouteErrorPage } from "@/pages/ErrorPages";
import { ForgotPasswordPage } from "@/pages/ForgotPasswordPage";
import { HomePage } from "@/pages/HomePage";
import { LoginPage } from "@/pages/LoginPage";
import { RegisterPage } from "@/pages/RegisterPage";
import { ResetPasswordPage } from "@/pages/ResetPasswordPage";

export const routes: RouteObject[] = [
  {
    // A "layout route": no path of its own; it draws the header and footer
    // and renders the matching child where it places <Outlet />.
    element: <Layout />,
    errorElement: <RouteErrorPage />,
    children: [
      { index: true, element: <HomePage /> },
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
      { path: "*", element: <NotFoundPage /> },
    ],
  },
];
