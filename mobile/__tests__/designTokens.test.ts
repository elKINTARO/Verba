import fs from "fs";
import path from "path";

import { screenTopFor } from "@/components/ScreenTitle";
import { avatar, control, layout, type } from "@/constants/theme";

const root = path.resolve(__dirname, "..");

function sourceFiles(dir: string): string[] {
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) return entry.name === "node_modules" ? [] : sourceFiles(full);
    return entry.name.endsWith(".tsx") ? [full] : [];
  });
}

const screens = [...sourceFiles(path.join(root, "app")), ...sourceFiles(path.join(root, "components"))];

function offenders(match: (source: string) => string[]): string[] {
  return screens.flatMap((file) =>
    match(fs.readFileSync(file, "utf8")).map((hit) => `${path.relative(root, file)} → ${hit}`),
  );
}

it("sets no font size by hand — every size comes from the scale", () => {
  expect(offenders((s) => (s.match(/fontSize: \d+/g) ?? []))).toEqual([]);
});

it("sizes no avatar by hand — a person is the same size on every screen", () => {
  expect(
    offenders((s) => (s.match(/<Avatar[^/>]*size=\{\d+\}/g) ?? []).map((m) => m.replace(/\s+/g, " ")))
  ).toEqual([]);
});

it("sets no vertical offset by hand — offsets come from the spacing scale", () => {
  expect(offenders((s) => (s.match(/paddingTop: \d+/g) ?? []))).toEqual([]);
});

it("gives every row its height from the scale, so no list drifts from the others", () => {
  const rows = /\w*[rR]ow\w*: \{[^}]*paddingVertical: ([^,\n]+)/g;
  expect(
    offenders((s) =>
      [...s.matchAll(rows)].filter((m) => !m[1].startsWith("layout.")).map((m) => m[0]),
    ),
  ).toEqual([]);
});

it("reads no palette directly — a colour that skips the hook stops following the theme", () => {
  expect(offenders((s) => (s.match(/\b(lightColors|darkColors)\b/g) ?? []))).toEqual([]);
});

it("paints nothing with a colour of its own — a raw hex cannot follow the theme", () => {
  const shadows = /shadowColor: "#000"/g;
  expect(
    offenders((s) => s.replace(shadows, "").match(/"#[0-9A-Fa-f]{3,8}"/g) ?? []),
  ).toEqual([]);
});

it("mixes no colour of its own — an rgba() written by hand ignores the theme", () => {
  expect(offenders((s) => (s.match(/rgba?\(/g) ?? []))).toEqual([]);
});

const CHAT_SURFACES = ["app/chat/[chatId].tsx", "components/MessageBubble.tsx", "components/MessageRow.tsx"];

it("rounds the chat's corners from the scale, so bubbles and pills cannot drift apart", () => {
  const offending = CHAT_SURFACES.flatMap((file) => {
    const source = fs.readFileSync(path.join(root, file), "utf8");
    return (source.match(/borderRadius: \d+/g) ?? []).map((hit) => `${file} → ${hit}`);
  });

  expect(offending).toEqual([]);
});

it("keeps the scale small enough to be a scale", () => {
  expect(Object.keys(type)).toHaveLength(8);
  expect(Object.keys(avatar)).toHaveLength(5);
});

it("sets no font weight by hand — weight comes from the font family", () => {
  expect(offenders((s) => (s.match(/fontWeight:/g) ?? []))).toEqual([]);
});

it("names no font family by hand", () => {
  expect(offenders((s) => (s.match(/fontFamily: "/g) ?? []))).toEqual([]);
});

describe("where the top of a screen sits", () => {
  const OLD_FLAT_OFFSET = 56;

  it("lands in the same place on a browser, a flat Android and a notched phone", () => {
    expect(screenTopFor(0)).toBe(screenTopFor(24));
    expect(screenTopFor(24)).toBe(screenTopFor(44));
  });

  it("keeps the offset the app already had before the safe area was involved", () => {
    expect(screenTopFor(0)).toBe(OLD_FLAT_OFFSET);
  });

  it("never lets a tall notch cut into the title", () => {
    const tall = 72;

    expect(screenTopFor(tall)).toBeGreaterThan(tall);
    expect(screenTopFor(tall) - tall).toBe(layout.safeGap);
  });

  it("never goes below the flat offset, whatever the device reports", () => {
    for (const inset of [0, 8, 20, 24, 44, 47, 59]) {
      expect(screenTopFor(inset)).toBeGreaterThanOrEqual(OLD_FLAT_OFFSET);
    }
  });
});

it("gives a row without an avatar more air than one with", () => {
  expect(layout.cardRow).toBeGreaterThan(layout.rowVertical);
});

it("builds a chat row tall enough for the avatar it holds, with air above and below", () => {
  expect(avatar.chat).toBe(62);
  expect(control.chatRow).toBe(85);
  expect(control.chatRow - avatar.chat).toBeGreaterThanOrEqual(2 * layout.rowVertical);
});

it("keeps the chat header exactly as tall as the bar it sits in", () => {
  expect(avatar.compact + 2 * 8).toBe(layout.headerBar);
});

it("makes every tappable field at least as tall as a finger", () => {
  expect(control.height).toBeGreaterThanOrEqual(44);
  expect(control.tall).toBeGreaterThanOrEqual(control.height);
});

it("builds every search field from the one component, so two cannot drift apart", () => {
  const own = offenders((s) =>
    /<TextInput/.test(s) && /(search|Search)/.test(s)
      ? (s.match(/testID="[\w-]*search[\w-]*"/g) ?? [])
      : [],
  ).filter((hit) => !hit.startsWith("components/SearchField.tsx"));

  expect(own).toEqual([]);
});

it("actually read the screens, rather than passing on an empty search", () => {
  expect(screens.length).toBeGreaterThan(20);
  expect(screens.some((f) => f.endsWith("index.tsx"))).toBe(true);
});
