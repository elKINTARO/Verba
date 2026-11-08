import { Clipboard } from "react-native";

import { copyText } from "@/services/clipboard";

const setString = () => jest.spyOn(Clipboard, "setString") as unknown as jest.Mock;

afterEach(() => jest.restoreAllMocks());

it("hands the text to the platform clipboard", () => {
  const spy = setString().mockReturnValue(undefined);

  expect(copyText("IBAN UA00")).toBe(true);
  expect(spy).toHaveBeenCalledWith("IBAN UA00");
});

it("reports failure when the web clipboard refuses, instead of claiming success", () => {
  setString().mockReturnValue(false);

  expect(copyText("IBAN UA00")).toBe(false);
});

it("survives a runtime with no clipboard module at all", () => {
  setString().mockImplementation(() => {
    throw new Error("TurboModuleRegistry.getEnforcing(...): 'Clipboard' could not be found");
  });

  expect(copyText("IBAN UA00")).toBe(false);
});
