import fs from "fs";
import path from "path";

const SOURCE_DIRS = ["app", "hooks", "services", "components"];

const LAZY_MODULES = ["expo-notifications", "@sentry/react-native"];

function sourceFiles(dir: string): string[] {
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) return sourceFiles(full);
    return /\.tsx?$/.test(entry.name) ? [full] : [];
  });
}

it.each(LAZY_MODULES)("nothing imports %s at module scope", (packageName) => {
  const root = path.join(__dirname, "..");
  const staticImport = new RegExp(
    String.raw`^\s*import\s+(?!type\s)[^;]*from\s+["']${packageName}["']`,
    "m",
  );

  const offenders = SOURCE_DIRS.flatMap((dir) => sourceFiles(path.join(root, dir)))
    .map((file) => ({ file: path.relative(root, file), text: fs.readFileSync(file, "utf8") }))
    .filter(({ text }) => staticImport.test(text))
    .map(({ file }) => file);

  expect(offenders).toEqual([]);
});
