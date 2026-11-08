import fs from "fs";
import path from "path";

const root = path.resolve(__dirname, "..");

function sourceFiles(dir: string): string[] {
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) return entry.name === "node_modules" ? [] : sourceFiles(full);
    return entry.name.endsWith(".tsx") ? [full] : [];
  });
}

function inputElements(source: string): string[] {
  return source.match(/<TextInput\s[\s\S]*?\/>/g) ?? [];
}

function styleProp(element: string): string | null {
  return element.match(/style=\{([\s\S]*?)\}\s/)?.[1] ?? null;
}

function inputStyleNames(source: string): string[] {
  return inputElements(source).flatMap((el) => {
    const prop = styleProp(el);
    return prop ? [...prop.matchAll(/styles\.(\w+)/g)].map((m) => m[1]) : [];
  });
}

function baseInputStyleNames(source: string): string[] {
  return inputElements(source).flatMap((el) => {
    const first = styleProp(el)?.match(/styles\.(\w+)/);
    return first ? [first[1]] : [];
  });
}

function styleBlock(source: string, name: string): string | null {
  const match = source.match(new RegExp(`\\b${name}:\\s*\\{([^{}]*)\\}`));
  return match ? match[1] : null;
}

const offenders: string[] = [];

for (const file of [...sourceFiles(path.join(root, "app")), ...sourceFiles(path.join(root, "components"))]) {
  const source = fs.readFileSync(file, "utf8");
  for (const name of new Set(inputStyleNames(source))) {
    const block = styleBlock(source, name);
    if (!block || !/\bflex:\s*1\b/.test(block)) continue;
    if (!/\bminWidth:\s*0\b/.test(block)) {
      offenders.push(`${path.relative(root, file)} → styles.${name}`);
    }
  }
}

const hugged: string[] = [];

for (const file of [...sourceFiles(path.join(root, "app")), ...sourceFiles(path.join(root, "components"))]) {
  const source = fs.readFileSync(file, "utf8");
  for (const name of new Set(baseInputStyleNames(source))) {
    const block = styleBlock(source, name);
    if (!block) continue;
    if (/\bopacity:\s*0\b/.test(block)) continue;
    const hasRoom = /\b(height|minHeight|paddingVertical|paddingTop|padding):\s*(?!0\b)[\w.]+/.test(
      block,
    );
    const ringOff = /\boutlineWidth:\s*0\b/.test(block);
    if (!hasRoom && !ringOff) hugged.push(`${path.relative(root, file)} → styles.${name}`);
  }
}

it("gives every flex-filling TextInput a minWidth of 0, or it cannot shrink on web", () => {
  expect(offenders).toEqual([]);
});

it("never lets the browser's focus ring land on the text itself", () => {
  expect(hugged).toEqual([]);
});

it("actually inspected the inputs, rather than passing on an empty search", () => {
  const composer = fs.readFileSync(path.join(root, "components/Composer.tsx"), "utf8");
  expect(inputStyleNames(composer)).toContain("input");
  expect(baseInputStyleNames(composer)).toContain("input");
});
