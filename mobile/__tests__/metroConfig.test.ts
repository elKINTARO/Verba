import fs from "fs";
import path from "path";

it("metro config keeps Sentry's debug-id stamping", () => {
  const source = fs.readFileSync(path.join(__dirname, "..", "metro.config.js"), "utf8");
  const code = source.replace(/\/\/.*$/gm, "");
  expect(code).toMatch(/getSentryExpoConfig\(__dirname\)/);
  expect(code).not.toMatch(/getDefaultConfig/);
});
