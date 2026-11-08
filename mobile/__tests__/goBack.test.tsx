import { fireEvent, render } from "@testing-library/react-native";
import React from "react";

import { ChatHeader } from "@/components/ChatHeader";
import { ScreenTitle } from "@/components/ScreenTitle";

const mockBack = jest.fn();
const mockReplace = jest.fn();
let mockCanGoBack = true;

jest.mock("expo-router", () => ({
  useRouter: () => ({
    back: mockBack,
    replace: mockReplace,
    push: jest.fn(),
    canGoBack: () => mockCanGoBack,
  }),
}));

jest.mock("@/i18n/useT", () => ({
  useT: () => (key: string) => key,
  useUiLang: () => "uk",
}));

beforeEach(() => {
  mockBack.mockReset();
  mockReplace.mockReset();
  mockCanGoBack = true;
});

const press = async (view: Awaited<ReturnType<typeof render>>) =>
  fireEvent.press(view.getByTestId("screen-back"));

const header = () =>
  render(<ChatHeader title="Тестовий" />);

describe("the back arrow when there is nothing behind it", () => {
  it("goes back from the chat header the normal way", async () => {
    await press(await header());

    expect(mockBack).toHaveBeenCalled();
    expect(mockReplace).not.toHaveBeenCalled();
  });

  it("still leaves the chat when the chat is the whole history — a reloaded web page", async () => {
    mockCanGoBack = false;

    await press(await header());

    expect(mockReplace).toHaveBeenCalledWith("/");
    expect(mockBack).not.toHaveBeenCalled();
  });

  it("goes back from a screen title the normal way", async () => {
    await press(await render(<ScreenTitle title="Новий чат" back />));

    expect(mockBack).toHaveBeenCalled();
  });

  it("leaves a reloaded screen title for the chat list rather than doing nothing", async () => {
    mockCanGoBack = false;

    await press(await render(<ScreenTitle title="Новий чат" back />));

    expect(mockReplace).toHaveBeenCalledWith("/");
  });

  it("keeps the cross a dismiss, not a navigation", async () => {
    mockCanGoBack = false;
    const dismiss = jest.fn();

    const view = await render(<ScreenTitle title="2" onClose={dismiss} />);
    await fireEvent.press(view.getByTestId("screen-close"));

    expect(dismiss).toHaveBeenCalled();
    expect(mockReplace).not.toHaveBeenCalled();
  });
});
