/**
 * The pages as a user experiences them: render the whole app at an address,
 * type into labelled fields, click buttons, read what appears.
 */

import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { ANONYMOUS, fakeApi, LEA, renderApp } from "@/test/utils";

const CSRF = { body: { csrf_token: "t" }, cookies: { lms_csrf: "t" } };

describe("layout", () => {
  it("offers login and registration to visitors", async () => {
    fakeApi({ "GET /api/me": ANONYMOUS });
    renderApp("/");
    expect(await screen.findByRole("link", { name: "Se connecter" })).toBeVisible();
    expect(screen.getByRole("link", { name: "Créer un compte" })).toBeVisible();
    expect(document.title).toBe("Apprendre");
  });

  it("greets a logged-in user and logs out", async () => {
    const { calls } = fakeApi({
      "GET /api/me": { body: LEA },
      "GET /api/auth/csrf": CSRF,
      "POST /api/auth/logout": { status: 204 },
    });
    renderApp("/");
    expect(await screen.findByRole("heading", { name: "Bonjour, Léa Martin" })).toBeVisible();

    await userEvent.click(screen.getByRole("button", { name: "Se déconnecter" }));
    expect(await screen.findByRole("link", { name: "Se connecter" })).toBeVisible();
    expect(calls.some((call) => call.method === "POST" && call.path === "/api/auth/logout")).toBe(
      true,
    );
  });

  it("shows a French page for unknown addresses", async () => {
    fakeApi({ "GET /api/me": ANONYMOUS });
    renderApp("/nulle-part");
    expect(await screen.findByRole("heading", { name: "Page introuvable" })).toBeVisible();
  });
});

describe("protected pages", () => {
  it("send visitors to the login page, then back", async () => {
    fakeApi({
      "GET /api/me": ANONYMOUS,
      "GET /api/auth/csrf": CSRF,
      "POST /api/auth/login": { body: LEA },
    });
    const { router } = renderApp("/mon-compte");

    expect(await screen.findByRole("heading", { name: "Connexion" })).toBeVisible();
    expect(router.state.location.pathname).toBe("/connexion");
    expect(router.state.location.search).toBe("?suite=%2Fmon-compte");
    expect(screen.getByText("Connectez-vous pour accéder à cette page.")).toBeVisible();

    await userEvent.type(screen.getByLabelText("Adresse e-mail"), "lea@example.com");
    await userEvent.type(screen.getByLabelText("Mot de passe"), "Apprendre2026");
    await userEvent.click(screen.getByRole("button", { name: "Se connecter" }));

    expect(await screen.findByRole("heading", { name: "Mon compte" })).toBeVisible();
    expect(router.state.location.pathname).toBe("/mon-compte");
    expect(screen.getByText("lea@example.com")).toBeVisible();
  });

  it("ignore a login redirect to another site", async () => {
    fakeApi({ "GET /api/me": { body: LEA } });
    const { router } = renderApp("/connexion?suite=https://evil.example");
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/");
    });
  });
});

describe("login form", () => {
  it("shows the server's French message and clears the password", async () => {
    fakeApi({
      "GET /api/me": ANONYMOUS,
      "GET /api/auth/csrf": CSRF,
      "POST /api/auth/login": {
        status: 401,
        body: { detail: "Adresse e-mail ou mot de passe incorrect.", code: "invalid_credentials" },
      },
    });
    renderApp("/connexion");
    await userEvent.type(await screen.findByLabelText("Adresse e-mail"), "lea@example.com");
    await userEvent.type(screen.getByLabelText("Mot de passe"), "mauvais");
    await userEvent.click(screen.getByRole("button", { name: "Se connecter" }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Adresse e-mail ou mot de passe incorrect.");
    expect(alert).toHaveFocus();
    expect(screen.getByLabelText("Mot de passe")).toHaveValue("");
  });
});

describe("registration form", () => {
  it("checks the confirmation locally, without calling the server", async () => {
    const { calls } = fakeApi({ "GET /api/me": ANONYMOUS });
    renderApp("/inscription");
    await userEvent.type(await screen.findByLabelText("Mot de passe"), "Apprendre2026");
    await userEvent.type(screen.getByLabelText("Confirmation du mot de passe"), "Apprendre2027");
    await userEvent.click(screen.getByRole("button", { name: "Créer mon compte" }));

    const confirmation = screen.getByLabelText("Confirmation du mot de passe");
    expect(confirmation).toHaveAttribute("aria-invalid", "true");
    expect(confirmation).toHaveAccessibleDescription(
      "Les deux mots de passe ne sont pas identiques.",
    );
    expect(calls.filter((call) => call.method === "POST")).toHaveLength(0);
  });

  it("places the server's validation messages under their fields", async () => {
    fakeApi({
      "GET /api/me": ANONYMOUS,
      "GET /api/auth/csrf": CSRF,
      "POST /api/auth/register": {
        status: 422,
        body: {
          detail: "Les données envoyées sont invalides.",
          code: "validation_error",
          errors: [
            {
              location: "body",
              field: "password",
              message: "Le mot de passe doit contenir au moins une lettre et un chiffre.",
              type: "value_error",
            },
          ],
        },
      },
    });
    renderApp("/inscription");
    await userEvent.type(await screen.findByLabelText("Nom affiché"), "Léa");
    await userEvent.type(screen.getByLabelText("Adresse e-mail"), "lea@example.com");
    await userEvent.type(screen.getByLabelText("Mot de passe"), "aaaaaaaaaaaa");
    await userEvent.type(screen.getByLabelText("Confirmation du mot de passe"), "aaaaaaaaaaaa");
    await userEvent.click(screen.getByRole("button", { name: "Créer mon compte" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Certains champs sont à corriger.");
    expect(screen.getByLabelText("Mot de passe")).toHaveAccessibleDescription(
      expect.stringContaining("au moins une lettre et un chiffre") as string,
    );
  });
});

describe("password reset", () => {
  it("shows the server's neutral confirmation", async () => {
    fakeApi({
      "GET /api/me": ANONYMOUS,
      "GET /api/auth/csrf": CSRF,
      "POST /api/auth/password-reset": {
        body: { detail: "Si un compte existe pour cette adresse, un e-mail a été envoyé." },
      },
    });
    renderApp("/mot-de-passe-oublie");
    await userEvent.type(await screen.findByLabelText("Adresse e-mail"), "qui@example.com");
    await userEvent.click(screen.getByRole("button", { name: "Envoyer le lien" }));
    expect(await screen.findByRole("status")).toHaveTextContent(
      "Si un compte existe pour cette adresse",
    );
  });

  it("sets the new password and returns to login with a confirmation", async () => {
    const { calls } = fakeApi({
      "GET /api/me": ANONYMOUS,
      "GET /api/auth/csrf": CSRF,
      "POST /api/auth/password-reset/confirm": { status: 204 },
    });
    const { router } = renderApp("/reinitialiser-mot-de-passe?token=abcdefghijklmnopqrstuvwxyz");
    await userEvent.type(await screen.findByLabelText("Nouveau mot de passe"), "Nouveau2026x");
    await userEvent.type(screen.getByLabelText("Confirmation"), "Nouveau2026x");
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer le mot de passe" }));

    expect(await screen.findByText(/Votre mot de passe a été modifié/)).toBeVisible();
    expect(router.state.location.pathname).toBe("/connexion");
    expect(calls.at(-1)?.body).toEqual({
      token: "abcdefghijklmnopqrstuvwxyz",
      new_password: "Nouveau2026x",
    });
  });

  it("explains a link without token", async () => {
    fakeApi({ "GET /api/me": ANONYMOUS });
    renderApp("/reinitialiser-mot-de-passe");
    expect(await screen.findByRole("alert")).toHaveTextContent("Ce lien est incomplet.");
  });
});

describe("account page", () => {
  it("saves the profile and updates the header", async () => {
    const { calls } = fakeApi({
      "GET /api/me": { body: LEA },
      "GET /api/auth/csrf": CSRF,
      "PATCH /api/me": (call) => ({
        body: { ...LEA, ...(call.body as object), interests: ["Python", "statistiques"] },
      }),
    });
    renderApp("/mon-compte");
    const name = await screen.findByLabelText("Nom affiché");
    await userEvent.clear(name);
    await userEvent.type(name, "Léa M.");
    await userEvent.selectOptions(screen.getByLabelText("Niveau"), "Intermédiaire");
    await userEvent.clear(screen.getByLabelText("Centres d’intérêt"));
    await userEvent.type(screen.getByLabelText("Centres d’intérêt"), "Python,  statistiques , ");
    await userEvent.click(screen.getByRole("button", { name: "Enregistrer" }));

    expect(await screen.findByText("Profil enregistré.")).toBeVisible();
    expect(calls.at(-1)?.body).toEqual({
      display_name: "Léa M.",
      level: "intermediate",
      interests: ["Python", "statistiques"],
    });
    // The form now shows what the server stored.
    expect(screen.getByLabelText("Centres d’intérêt")).toHaveValue("Python, statistiques");
    const header = screen.getByRole("banner");
    expect(within(header).getByRole("link", { name: /Léa M\./ })).toBeVisible();
  });

  it("returns to the login page when the session has expired", async () => {
    let loggedIn = true;
    fakeApi({
      "GET /api/me": () => (loggedIn ? { body: LEA } : ANONYMOUS),
      "GET /api/auth/csrf": CSRF,
      "DELETE /api/me/sessions": () => {
        loggedIn = false;
        return {
          status: 401,
          body: {
            detail: "Votre session a expiré. Veuillez vous reconnecter.",
            code: "session_expired",
          },
        };
      },
    });
    const { router } = renderApp("/mon-compte");
    await userEvent.click(
      await screen.findByRole("button", { name: "Déconnecter mes autres appareils" }),
    );
    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/connexion");
    });
  });
});

describe("keyboard focus", () => {
  it("moves to the main area after navigation, not on first load", async () => {
    fakeApi({ "GET /api/me": ANONYMOUS });
    renderApp("/");
    const link = await screen.findByRole("link", { name: "Se connecter" });
    expect(screen.getByRole("main")).not.toHaveFocus();
    await userEvent.click(link);
    await screen.findByRole("heading", { name: "Connexion" });
    expect(screen.getByRole("main")).toHaveFocus();
  });
});
