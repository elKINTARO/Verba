const KEY = "verba.ui_lang";

function blockStorage() {
  Object.defineProperty(globalThis, "localStorage", {
    configurable: true,
    get() {
      throw new Error("Access is denied for this document.");
    },
  });
}

function dropStorage() {
  Object.defineProperty(globalThis, "localStorage", {
    configurable: true,
    value: undefined,
    writable: true,
  });
}

function load() {
  jest.resetModules();
  return require("@/services/webStorage") as typeof import("@/services/webStorage");
}

afterEach(() => dropStorage());

describe("storage a browser refuses to give us", () => {
  it("reads null instead of throwing", () => {
    blockStorage();
    const { readLocal } = load();

    expect(readLocal(KEY)).toBeNull();
  });

  it("writes without throwing", () => {
    blockStorage();
    const { writeLocal } = load();

    expect(() => writeLocal(KEY, "uk")).not.toThrow();
  });

  it("still remembers within the tab, so a signed-in person is not thrown out", () => {
    blockStorage();
    const { readLocal, writeLocal } = load();

    writeLocal("verba.access_token", "jwt-value");

    expect(readLocal("verba.access_token")).toBe("jwt-value");
  });

  it("forgets on request even when only memory holds it", () => {
    blockStorage();
    const { readLocal, removeLocal, writeLocal } = load();

    writeLocal("verba.access_token", "jwt-value");
    removeLocal("verba.access_token");

    expect(readLocal("verba.access_token")).toBeNull();
  });

  it("keeps choosing a language rather than white-screening the landing", () => {
    blockStorage();
    Object.defineProperty(globalThis, "navigator", {
      configurable: true,
      writable: true,
      value: { languages: ["uk-UA", "en-US"] },
    });
    jest.resetModules();
    const { preferredLang } = require("@/i18n/preferredLang") as typeof import("@/i18n/preferredLang");

    expect(preferredLang()).toBe("uk");
  });
});

describe("storage that is simply absent, as on native", () => {
  it("reads null and writes nothing, with no error", () => {
    dropStorage();
    const { readLocal, writeLocal } = load();

    expect(readLocal(KEY)).toBeNull();
    expect(() => writeLocal(KEY, "uk")).not.toThrow();
    expect(readLocal(KEY)).toBe("uk");
  });
});
