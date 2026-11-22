import { act, fireEvent, render } from "@testing-library/react-native";
import React from "react";

const mockReplace = jest.fn();
const mockPush = jest.fn();
jest.mock("expo-router", () => ({
  useRouter: () => ({ replace: mockReplace, push: mockPush, back: jest.fn(), canGoBack: () => true }),
}));

jest.mock("react-native-safe-area-context", () => ({
  useSafeAreaInsets: () => ({ top: 0, bottom: 0, left: 0, right: 0 }),
}));

jest.mock("@/i18n/preferredLang", () => ({ preferredLang: () => "uk" }));

const mockSave = jest.fn();
let mockError: unknown = null;
let mockGender: string | null = "female";
jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({
    data: { id: "u1", display_name: "", reading_language: "uk", gender: mockGender },
  }),
  useUpdateProfile: () => ({ mutate: mockSave, isPending: false, get error() { return mockError; } }),
}));

import AboutScreen from "@/app/(auth)/about";
import ReadingScreen from "@/app/(auth)/reading";
import { STRINGS } from "@/i18n/strings";

const start = STRINGS.action_start_chatting.uk;
const next = STRINGS.action_next.uk;

beforeEach(() => {
  mockSave.mockReset();
  mockReplace.mockReset();
  mockPush.mockReset();
  mockError = null;
  mockGender = "female";
});

async function typeName(view: Awaited<ReturnType<typeof render>>, name: string) {
  await act(async () => fireEvent.changeText(view.getByTestId("about-name"), name));
}

describe("the last step, name and picture", () => {
  it("will not go on while the name is empty or only spaces", async () => {
    const view = await render(<AboutScreen />);

    await fireEvent.press(view.getByText(start));
    await typeName(view, "   ");
    await fireEvent.press(view.getByText(start));

    expect(mockSave).not.toHaveBeenCalled();
  });

  it("saves the trimmed name and opens the app", async () => {
    const view = await render(<AboutScreen />);

    await typeName(view, "  Ada ");
    await fireEvent.press(view.getByText(start));

    expect(mockSave).toHaveBeenCalledWith({ display_name: "Ada" }, expect.anything());
    mockSave.mock.calls[0][1].onSuccess();
    expect(mockReplace).toHaveBeenCalledWith("/");
  });

  it("asks the gender afterwards when an older account never answered it", async () => {
    mockGender = null;
    const view = await render(<AboutScreen />);

    await typeName(view, "Ada");
    await fireEvent.press(view.getByText(start));
    mockSave.mock.calls[0][1].onSuccess();

    expect(mockReplace).toHaveBeenCalledWith("/(auth)/gender");
  });

  it("offers the drawn pictures next to the name", async () => {
    const view = await render(<AboutScreen />);

    expect(view.getByTestId("avatar-choice-1")).toBeTruthy();
  });

  it("carries no step dots: the account already works by now", async () => {
    const view = await render(<AboutScreen />);

    expect(view.queryByRole("progressbar")).toBeNull();
  });
});

describe("the reading language step", () => {
  it("starts on the language chosen on the welcome screen", async () => {
    const view = await render(<ReadingScreen />);

    expect(view.getByTestId("reading-uk").props.accessibilityState.selected).toBe(true);
  });

  it("saves the chosen language and goes on to the gender question", async () => {
    const view = await render(<ReadingScreen />);

    await fireEvent.press(view.getByTestId("reading-fr"));
    await fireEvent.press(view.getByText(next));

    expect(mockSave).toHaveBeenCalledWith({ reading_language: "fr" }, expect.anything());
    mockSave.mock.calls[0][1].onSuccess();
    expect(mockPush).toHaveBeenCalledWith("/(auth)/gender");
  });

  it("finds a language by its name in the app's language", async () => {
    const view = await render(<ReadingScreen />);

    await fireEvent.changeText(view.getByTestId("language-search"), "Нім");

    expect(view.getByTestId("reading-de")).toBeTruthy();
    expect(view.queryByTestId("reading-fr")).toBeNull();
  });

  it("shows the third of four dots as the current step", async () => {
    const view = await render(<ReadingScreen />);

    expect(view.getByRole("progressbar").props.accessibilityValue).toEqual({ min: 1, max: 4, now: 3 });
  });
});
