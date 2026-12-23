import { describe, expect, it } from "vitest";

import { ApiError } from "@/api/client";
import { fillDays } from "@/studio/chartData";

import { toFormErrors } from "./formErrors";
import { formatDate } from "./labels";
import { loginPathFor, safeNextPath } from "./redirect";

describe("safeNextPath", () => {
  it.each([
    ["/mon-compte", "/mon-compte"],
    ["/cours/python?onglet=2", "/cours/python?onglet=2"],
    [null, "/"],
    ["", "/"],
    ["https://evil.example", "/"],
    ["//evil.example", "/"],
    ["/\\evil.example", "/"],
    ["/\t/evil.example", "/"],
    ["javascript:alert(1)", "/"],
  ])("%s -> %s", (input, expected) => {
    expect(safeNextPath(input)).toBe(expected);
  });

  it("builds login links that come back", () => {
    expect(loginPathFor("/mon-compte")).toBe("/connexion?suite=%2Fmon-compte");
    expect(loginPathFor("/")).toBe("/connexion");
  });
});

describe("toFormErrors", () => {
  const error = new ApiError(422, "validation_error", "Les données envoyées sont invalides.", [
    { location: "body", field: "email", message: "Adresse e-mail invalide.", type: "value_error" },
    { location: "body", field: "token", message: "Lien invalide.", type: "value_error" },
  ]);

  it("places known fields and reports the others in the general message", () => {
    expect(toFormErrors(error, ["email"])).toEqual({
      fields: { email: "Adresse e-mail invalide." },
      form: "Lien invalide.",
    });
  });

  it("summarises when every error has its field", () => {
    expect(toFormErrors(error, ["email", "token"]).form).toBe("Certains champs sont à corriger.");
  });

  it("uses the server's detail for other errors", () => {
    const conflict = new ApiError(409, "email_taken", "Cette adresse est déjà utilisée.");
    expect(toFormErrors(conflict, ["email"])).toEqual({
      fields: {},
      form: "Cette adresse est déjà utilisée.",
    });
  });
});

describe("formatDate", () => {
  it("writes dates the French way", () => {
    expect(formatDate("2026-12-13T10:00:00Z")).toBe("13 décembre 2026");
  });
});

describe("fillDays", () => {
  it("gives every day of the period, with zero for quiet days", () => {
    const days = fillDays([{ day: "2026-12-21", active_users: 3, events: 9 }], 3, "2026-12-22");
    expect(days).toEqual([
      { day: "2026-12-20", active_users: 0, events: 0 },
      { day: "2026-12-21", active_users: 3, events: 9 },
      { day: "2026-12-22", active_users: 0, events: 0 },
    ]);
  });
});
