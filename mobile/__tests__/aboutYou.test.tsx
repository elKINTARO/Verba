import { act, fireEvent, render } from "@testing-library/react-native";
import React from "react";

const mockReplace = jest.fn();
jest.mock("expo-router", () => ({
  useRouter: () => ({ replace: mockReplace, push: jest.fn(), back: jest.fn(), canGoBack: () => true }),
}));

jest.mock("react-native-safe-area-context", () => ({
  useSafeAreaInsets: () => ({ top: 0, bottom: 0, left: 0, right: 0 }),
}));

jest.mock("@/i18n/preferredLang", () => ({ preferredLang: () => "uk" }));

const mockSave = jest.fn();
let mockError: unknown = null;
jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: { id: "u1", display_name: "", reading_language: "uk" } }),
  useUpdateProfile: () => ({ mutate: mockSave, isPending: false, get error() { return mockError; } }),
}));

import AboutScreen from "@/app/(auth)/about";
import { STRINGS } from "@/i18n/strings";

const next = STRINGS.action_next.uk;

beforeEach(() => {
  mockSave.mockReset();
  mockReplace.mockReset();
  mockError = null;
});

async function typeName(view: Awaited<ReturnType<typeof render>>, name: string) {
  await act(async () => fireEvent.changeText(view.getByTestId("about-name"), name));
}

it("will not go on while the name is empty or only spaces", async () => {
  const view = await render(<AboutScreen />);

  await fireEvent.press(view.getByText(next));
  await typeName(view, "   ");
  await fireEvent.press(view.getByText(next));

  expect(mockSave).not.toHaveBeenCalled();
});

it("saves name, reading language and the extra languages in one go, then asks the gender", async () => {
  const view = await render(<AboutScreen />);

  await typeName(view, "  Ada ");
  await fireEvent.press(view.getByTestId("reading-fr"));
  await fireEvent.press(view.getByTestId("understood-en"));
  await fireEvent.press(view.getByTestId("understood-pl"));
  await fireEvent.press(view.getByText(next));

  expect(mockSave).toHaveBeenCalledWith(
    { display_name: "Ada", reading_language: "fr", understood_languages: ["en", "pl"] },
    expect.anything(),
  );
  mockSave.mock.calls[0][1].onSuccess();
  expect(mockReplace).toHaveBeenCalledWith("/(auth)/gender");
});

it("does not offer the reading language again among the ones understood", async () => {
  const view = await render(<AboutScreen />);

  expect(view.queryByTestId("understood-uk")).toBeNull();
  await fireEvent.press(view.getByTestId("reading-en"));
  expect(view.queryByTestId("understood-en")).toBeNull();
  expect(view.getByTestId("understood-uk")).toBeTruthy();
});

it("drops a language from the understood ones when it becomes the reading language", async () => {
  const view = await render(<AboutScreen />);

  await typeName(view, "Ada");
  await fireEvent.press(view.getByTestId("understood-en"));
  await fireEvent.press(view.getByTestId("reading-en"));
  await fireEvent.press(view.getByText(next));

  expect(mockSave.mock.calls[0][0].understood_languages).toEqual([]);
});

it("shows the fourth of five dots as the current step", async () => {
  const view = await render(<AboutScreen />);

  expect(view.getByRole("progressbar").props.accessibilityValue).toEqual({ min: 1, max: 5, now: 4 });
});
