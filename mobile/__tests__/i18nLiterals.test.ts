import fs from "fs";
import path from "path";

import { STRINGS, UI_LANGS } from "@/i18n/strings";

const root = path.resolve(__dirname, "..");

function sourceFiles(dir: string): string[] {
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) return entry.name === "node_modules" ? [] : sourceFiles(full);
    return entry.name.endsWith(".tsx") ? [full] : [];
  });
}

const screens = [
  ...sourceFiles(path.join(root, "app")),
  ...sourceFiles(path.join(root, "components")),
];

const ALLOWED = ["This build is misconfigured", "·"];

function offenders(match: (source: string) => string[]): string[] {
  return screens.flatMap((file) =>
    match(fs.readFileSync(file, "utf8"))
      .filter((hit) => !ALLOWED.some((allowed) => hit.includes(allowed)))
      .map((hit) => `${path.relative(root, file)} → ${hit}`),
  );
}

it("puts no sentence on a screen by hand — a literal is a tenth language nobody chose", () => {
  const written = /<Text[^>]*>\s*([^<>{}][^<>{}]*?)\s*<\/Text>/gs;
  expect(offenders((s) => [...s.matchAll(written)].map((m) => m[1]))).toEqual([]);
});

it('puts no sentence in braces either — {"text"} is the same literal wearing a disguise', () => {
  const braced = />\s*\{\s*(["'`])([^"'`{}$]*\p{L}{2,}[^"'`{}$]*)\1\s*\}/gsu;
  expect(offenders((s) => [...s.matchAll(braced)].map((m) => m[2]))).toEqual([]);
});

it("labels nothing by hand either — a placeholder is read out loud like any other text", () => {
  const props =
    /(?:placeholder|accessibilityLabel|accessibilityHint|title)=(?:"[^"]+"|\{\s*["'][^"']+["']\s*\})/g;
  expect(offenders((s) => s.match(props) ?? [])).toEqual([]);
});

it("actually read the screens, rather than passing on an empty search", () => {
  expect(screens.length).toBeGreaterThan(20);
  expect(screens.some((f) => f.endsWith("Composer.tsx"))).toBe(true);
});

it("says a failed upload and an unshowable photo differently, in every language", () => {
  for (const lang of UI_LANGS) {
    expect(STRINGS.attach_show_failed[lang]).not.toBe(STRINGS.attach_failed[lang]);
  }
});
