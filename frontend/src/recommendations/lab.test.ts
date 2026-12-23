import { describe, expect, it } from "vitest";

import type { AlgorithmInfo } from "@/api/types";

import {
  changedParameters,
  defaultParameters,
  formatScore,
  parseInterests,
  withSaved,
} from "./lab";

const MMR: AlgorithmInfo = {
  id: "tfidf_mmr",
  name: "TF-IDF + MMR",
  family: "content",
  summary: "",
  steps: [],
  formula: "",
  limitations: [],
  semantic: false,
  personalised: true,
  original: true,
  version: "1.0",
  available: true,
  parameters: {
    lambda: {
      label: "λ",
      help: "",
      kind: "number",
      default: 0.7,
      minimum: 0,
      maximum: 1,
      choices: [],
    },
    candidate_pool: {
      label: "Candidats",
      help: "",
      kind: "integer",
      default: 30,
      minimum: 1,
      maximum: 200,
      choices: [],
    },
  },
};

describe("parameters", () => {
  it("starts from the defaults and keeps saved values it still knows", () => {
    expect(defaultParameters(MMR)).toEqual({ lambda: 0.7, candidate_pool: 30 });
    expect(withSaved(MMR, { lambda: 0.4, removed: 1 })).toEqual({
      lambda: 0.4,
      candidate_pool: 30,
    });
    expect(changedParameters(MMR, { lambda: 0.4, candidate_pool: 30 })).toEqual({ lambda: 0.4 });
  });
});

describe("parseInterests", () => {
  it("splits on commas, trims and drops duplicates", () => {
    expect(parseInterests(" python, données ,, Python,  réseaux   informatiques")).toEqual([
      "python",
      "données",
      "réseaux informatiques",
    ]);
    expect(parseInterests("")).toEqual([]);
  });
});

describe("formatScore", () => {
  it("uses French decimals", () => {
    expect(formatScore(0.123456)).toBe("0,123");
    expect(formatScore(12)).toBe("12");
  });
});
