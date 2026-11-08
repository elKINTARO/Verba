import fs from "fs";
import path from "path";

import { LANGUAGES } from "@/constants/languages";
import { UI_LANGS } from "@/i18n/strings";

const root = path.resolve(__dirname, "..");
const read = (file: string) => fs.readFileSync(path.join(root, file), "utf8");

const declared = (() => {
  const union = read("types/user.ts").match(/export type ReadingLanguage =([^;]+);/);
  if (!union) throw new Error("ReadingLanguage union not found");
  return [...union[1].matchAll(/"([a-z]{2})"/g)].map((m) => m[1]);
})();

it("offers every declared language in the picker", () => {
  expect([...LANGUAGES.map((l) => l.code)].sort()).toEqual([...declared].sort());
});

it("has an interface translation for every language someone can read in", () => {
  expect([...UI_LANGS].sort()).toEqual([...declared].sort());
});

it.each(LANGUAGES)("$code carries a flag and both names", (lang) => {
  expect(lang.flag).not.toBe("");
  expect(lang.native.trim()).not.toBe("");
  expect(lang.english.trim()).not.toBe("");
});

it("has no duplicate codes, which would render two identical rows", () => {
  const codes = LANGUAGES.map((l) => l.code);
  expect(new Set(codes).size).toBe(codes.length);
});

it("names each language in its own script, so it is findable whatever the UI language is", () => {
  const endonyms = Object.fromEntries(LANGUAGES.map((l) => [l.code, l.native]));
  expect(endonyms.uk).toBe("Українська");
  expect(endonyms.de).toBe("Deutsch");
  expect(endonyms.pl).toBe("Polski");
  expect(endonyms.ru).toBe("Русский");
});

describe("the phone's own camera and photo screens", () => {
  const config = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "app.json"), "utf8")).expo;

  it("follow the phone's language instead of staying in English", () => {
    expect(config.ios.infoPlist.CFBundleAllowMixedLocalizations).toBe(true);
  });

  it("ask for the camera, photos and microphone in every language we read", () => {
    expect(Object.keys(config.locales).sort()).toEqual([...UI_LANGS].sort());
    for (const lang of UI_LANGS) {
      const file = JSON.parse(
        fs.readFileSync(path.join(__dirname, "..", config.locales[lang]), "utf8"),
      );
      expect(file.ios.NSCameraUsageDescription.trim()).not.toBe("");
      expect(file.ios.NSPhotoLibraryUsageDescription.trim()).not.toBe("");
      expect(file.ios.NSMicrophoneUsageDescription.trim()).not.toBe("");
    }
  });
});

it("uses the logo for the splash screen, light and dark", () => {
  const config = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "app.json"), "utf8")).expo;
  const splash = config.plugins.find((p: unknown) => Array.isArray(p) && p[0] === "expo-splash-screen")[1];
  expect(splash.image).toBe("./assets/verba/logo/mark-light.png");
  expect(splash.dark.image).toBe("./assets/verba/logo/mark-dark.png");
  for (const file of [
    config.icon,
    splash.image,
    splash.dark.image,
    config.android.adaptiveIcon.foregroundImage,
    config.android.adaptiveIcon.backgroundImage,
    config.android.adaptiveIcon.monochromeImage,
  ]) {
    expect(fs.existsSync(path.join(__dirname, "..", file))).toBe(true);
  }
});
