jest.mock("expo-updates", () => ({ __esModule: true, isEmbeddedLaunch: true, updateId: null }));
jest.mock("expo-constants", () => ({ expoConfig: { version: "1.0.0" } }));

import { appVersion } from "@/services/appVersion";

const updates: { isEmbeddedLaunch: boolean; updateId: string | null } = require("expo-updates");

afterEach(() => {
  updates.isEmbeddedLaunch = true;
  updates.updateId = null;
});

it("names the version the build shipped with", () => {
  expect(appVersion()).toBe("Verba 1.0.0");
});

it("adds which update is running, so a report says exactly what was on the phone", () => {
  updates.isEmbeddedLaunch = false;
  updates.updateId = "a1b2c3d4-0000-4000-8000-000000000000";

  expect(appVersion()).toBe("Verba 1.0.0 · a1b2c3d4");
});
