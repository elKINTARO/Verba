import { pickUiLang } from "@/i18n/preferredLang";

const KEY = "verba.ui_lang";

function fakeStorage() {
  const map = new Map<string, string>();
  return {
    getItem: (k: string) => map.get(k) ?? null,
    setItem: (k: string, v: string) => void map.set(k, v),
    removeItem: (k: string) => void map.delete(k),
  };
}

function loadModule(languages: string[], storage: ReturnType<typeof fakeStorage>) {
  jest.resetModules();
  Object.defineProperty(globalThis, "navigator", {
    value: { languages },
    configurable: true,
    writable: true,
  });
  Object.defineProperty(globalThis, "localStorage", {
    value: storage,
    configurable: true,
    writable: true,
  });
  return require("@/i18n/preferredLang") as typeof import("@/i18n/preferredLang");
}

describe("pickUiLang", () => {
  it("ignores region and case", () => {
    expect(pickUiLang(["uk-UA"])).toBe("uk");
    expect(pickUiLang(["uk_UA"])).toBe("uk");
    expect(pickUiLang(["NL"])).toBe("nl");
  });

  it("skips languages we do not ship and takes the next one the user listed", () => {
    expect(pickUiLang(["pt-BR", "nl-NL", "en-GB"])).toBe("nl");
  });

  it("gives up rather than guessing when we ship none of them", () => {
    expect(pickUiLang(["pt-BR", "cs"])).toBeNull();
    expect(pickUiLang([])).toBeNull();
  });
});

describe("preferredLang", () => {
  it("follows the device when nothing has been chosen", () => {
    const { preferredLang } = loadModule(["pl-PL", "en-US"], fakeStorage());
    expect(preferredLang()).toBe("pl");
  });

  it("falls back to English only when the device speaks nothing we ship", () => {
    const { preferredLang } = loadModule(["pt-BR"], fakeStorage());
    expect(preferredLang()).toBe("en");
  });

  it("lets an explicit choice override the device", () => {
    const { preferredLang, setPreferredLang } = loadModule(["uk-UA"], fakeStorage());
    setPreferredLang("en");
    expect(preferredLang()).toBe("en");
  });

  it("remembers the choice across a reload, so sign-up does not flip languages", () => {
    const storage = fakeStorage();
    loadModule(["uk-UA"], storage).setPreferredLang("en");

    const reloaded = loadModule(["uk-UA"], storage);
    expect(reloaded.preferredLang()).toBe("en");
  });

  it("ignores a stored value we no longer ship instead of showing empty strings", () => {
    const storage = fakeStorage();
    storage.setItem(KEY, "pt");
    const { preferredLang } = loadModule(["uk-UA"], storage);
    expect(preferredLang()).toBe("uk");
  });
});
