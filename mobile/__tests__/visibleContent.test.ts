import { hasVisibleContent } from "@/constants/text";

const ZWSP = "​";
const BOM = "﻿";
const SOFT_HYPHEN = "­";
const RLM = "\u200F";

describe("what counts as a name someone actually typed", () => {
  it("accepts anything a person can see", () => {
    for (const name of ["Реліз", "Q3 budget", "🎉", "a", "Проєкт 2026"]) {
      expect(hasVisibleContent(name)).toBe(true);
    }
  });

  it("refuses whitespace, the way trim() already did", () => {
    for (const blank of ["", " ", "   ", "\n\t "]) {
      expect(hasVisibleContent(blank)).toBe(false);
    }
  });

  it("refuses the invisible characters, whatever they are made of", () => {
    for (const blank of [ZWSP, ZWSP + ZWSP, BOM, SOFT_HYPHEN, RLM, ZWSP + " " + BOM]) {
      expect(hasVisibleContent(blank)).toBe(false);
    }
  });

  it("is why trim() was not enough — these survive it", () => {
    expect((ZWSP + ZWSP).trim()).not.toBe("");
    expect(SOFT_HYPHEN.trim()).not.toBe("");
  });

  it("still sees the visible part of a name that carries them", () => {
    expect(hasVisibleContent(ZWSP + "Реліз")).toBe(true);
    expect(hasVisibleContent("Q3" + BOM)).toBe(true);
  });
});
