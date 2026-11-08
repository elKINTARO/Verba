import * as Haptics from "expo-haptics";
import { Platform } from "react-native";

import { feelHold, feelPick } from "@/services/haptics";

const realOS = Platform.OS;

afterEach(() => {
  Object.defineProperty(Platform, "OS", { value: realOS, configurable: true });
  jest.restoreAllMocks();
});

it("stays silent in a browser, which has nothing to buzz", () => {
  Object.defineProperty(Platform, "OS", { value: "web", configurable: true });
  const bump = jest.spyOn(Haptics, "impactAsync");
  const tick = jest.spyOn(Haptics, "selectionAsync");

  feelHold();
  feelPick();

  expect(bump).not.toHaveBeenCalled();
  expect(tick).not.toHaveBeenCalled();
});

it("never lets a phone without a motor turn a tap into an error", async () => {
  jest.spyOn(Haptics, "impactAsync").mockRejectedValue(new Error("unavailable"));
  jest.spyOn(Haptics, "selectionAsync").mockRejectedValue(new Error("unavailable"));

  expect(() => {
    feelHold();
    feelPick();
  }).not.toThrow();
  await new Promise((resolve) => setTimeout(resolve, 0));
});

it("lets a long press on a chat in the list be felt too", () => {
  const source: string = require("fs").readFileSync(
    require("path").join(__dirname, "..", "app", "(app)", "index.tsx"),
    "utf8",
  );

  expect(source).toMatch(/onLongPress=\{\(\) => \{\s*feelHold\(\);/);
});
