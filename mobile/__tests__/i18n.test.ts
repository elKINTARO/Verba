import { STRINGS, UI_LANGS, translate } from "@/i18n/strings";

const keys = Object.keys(STRINGS) as (keyof typeof STRINGS)[];

it("has at least the languages the product promises", () => {
  expect([...UI_LANGS].sort()).toEqual([
    "ar",
    "de",
    "en",
    "es",
    "fr",
    "it",
    "nl",
    "pl",
    "ro",
    "ru",
    "tr",
    "uk",
  ]);
});

it.each(UI_LANGS)("translates every key into %s", (lang) => {
  const missing = keys.filter((key) => {
    const value = (STRINGS[key] as Record<string, string | undefined>)[lang];
    return typeof value !== "string" || value.trim() === "";
  });
  expect(missing).toEqual([]);
});

it("returns the string itself, not the key, for every language", () => {
  for (const lang of UI_LANGS) {
    for (const key of keys) {
      expect(translate(lang, key)).not.toBe(key);
    }
  }
});

it("does not silently reuse the English text for a new language", () => {
  for (const lang of UI_LANGS) {
    if (lang === "en") continue;
    const identical = keys.filter(
      (key) => (STRINGS[key] as Record<string, string>)[lang] === STRINGS[key].en,
    );
    expect(identical.length).toBeLessThan(keys.length / 3);
  }
});
