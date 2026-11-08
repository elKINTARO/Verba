import { languageBadge, languageName } from "@/i18n/languageNames";

describe("a language standing on its own, as a label", () => {
  it("carries its flag, so a list of them is scannable without reading", () => {
    expect(languageBadge("fr")).toBe("🇫🇷 Français");
    expect(languageBadge("uk")).toBe("🇺🇦 Українська");
  });

  it("starts with a capital, unlike the word Intl hands back for running text", () => {
    for (const code of ["uk", "en", "fr", "es", "de", "pl", "ru", "it", "nl"]) {
      const name = languageBadge(code).split(" ")[1];
      expect(name[0]).toBe(name[0].toLocaleUpperCase());
    }
  });

  it("reads the same whoever is looking — it is the person's own language, not yours", () => {
    expect(languageBadge("fr")).toBe(languageBadge("fr"));
    expect(languageBadge("fr")).not.toContain("французька");
  });

  it("shows the bare code rather than a lone flag for a language we do not ship", () => {
    expect(languageBadge("ja")).toBe("JA");
  });

  it("shows nothing at all for nothing", () => {
    expect(languageBadge(null)).toBe("");
    expect(languageBadge(undefined)).toBe("");
  });
});

it("names a language in the reader's own language", () => {
  expect(languageName("fr", "uk").toLowerCase()).toBe("французька");
  expect(languageName("uk", "en").toLowerCase()).toBe("ukrainian");
  expect(languageName("de", "it").toLowerCase()).toBe("tedesco");
});

it("never returns an empty label for a supported language", () => {
  for (const code of ["uk", "en", "fr", "es", "de", "pl", "ru", "it", "nl"]) {
    for (const ui of ["uk", "en", "de"]) {
      expect(languageName(code, ui).trim()).not.toBe("");
    }
  }
});

function withoutIntlDisplayNames(assert: (name: typeof languageName) => void) {
  const original = (Intl as any).DisplayNames;
  delete (Intl as any).DisplayNames;
  try {
    jest.resetModules();
    assert(require("@/i18n/languageNames").languageName);
  } finally {
    (Intl as any).DisplayNames = original;
    jest.resetModules();
  }
}

it("falls back to the endonym when the platform has no Intl.DisplayNames", () => {
  withoutIntlDisplayNames((name) => {
    expect(name("fr", "uk")).toBe("Français");
    expect(name("pl", "uk")).toBe("Polski");
  });
});

it("falls back to the code for a language we do not ship", () => {
  withoutIntlDisplayNames((name) => {
    expect(name("ja", "uk")).toBe("JA");
  });
});

it("returns nothing for nothing, so a missing source_lang renders no label", () => {
  expect(languageName("", "uk")).toBe("");
});
