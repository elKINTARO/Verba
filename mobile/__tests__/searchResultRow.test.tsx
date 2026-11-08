import { splitOnMatch, whenLabel } from "@/components/SearchResultRow";

describe("highlighting the matched fragment", () => {
  it("splits around the term, case-insensitively", () => {
    expect(splitOnMatch("Договір підписано", "договір")).toEqual(["", "Договір", " підписано"]);
  });

  it("keeps the text's own casing, not the one that was typed", () => {
    const [, match] = splitOnMatch("IBAN FR76 3000", "fr76");
    expect(match).toBe("FR76");
  });

  it("leaves the text whole when the match was in the untranslated original", () => {
    expect(splitOnMatch("Договір підписано", "contrat")).toEqual(["Договір підписано", "", ""]);
  });

  it("does not highlight on an empty term", () => {
    expect(splitOnMatch("Договір", "   ")).toEqual(["Договір", "", ""]);
  });
});

describe("when a hit was written", () => {
  const NOON = new Date("2026-08-04T12:00:00Z");

  it("shows only the time for today, like the chat list does", () => {
    const label = whenLabel("2026-08-04T09:30:00Z", "uk", NOON);
    expect(label).toMatch(/^\d{1,2}:\d{2}/);
    expect(label).not.toMatch(/,/);
  });

  it("always names the day for anything older — a bare time would say nothing", () => {
    expect(whenLabel("2026-03-11T09:30:00Z", "uk", NOON)).toMatch(/,/);
  });

  it("adds the year once the hit is from another one", () => {
    expect(whenLabel("2025-03-11T09:30:00Z", "uk", NOON)).toMatch(/2025/);
    expect(whenLabel("2026-03-11T09:30:00Z", "uk", NOON)).not.toMatch(/2026/);
  });

  it("speaks the app's language, not the phone's", () => {
    expect(whenLabel("2026-03-11T09:30:00Z", "uk", NOON)).toMatch(/бер/);
    expect(whenLabel("2026-03-11T09:30:00Z", "en", NOON)).toMatch(/Mar/);
  });
});
