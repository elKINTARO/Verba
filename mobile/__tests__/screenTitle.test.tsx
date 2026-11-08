import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render } from "@testing-library/react-native";
import React from "react";
import { StyleSheet } from "react-native";

import { ScreenTitle } from "@/components/ScreenTitle";
import { layout, type } from "@/constants/theme";

const mockBack = jest.fn();

jest.mock("expo-router", () => ({
  useRouter: () => ({
    back: mockBack,
    push: jest.fn(),
    replace: jest.fn(),
    canGoBack: () => true,
  }),
}));

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: { id: "me", display_name: "Me", reading_language: "uk" } }),
}));

const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });

const show = (element: React.ReactElement) =>
  render(<QueryClientProvider client={client}>{element}</QueryClientProvider>);

const barStyle = (view: Awaited<ReturnType<typeof render>>) =>
  StyleSheet.flatten(view.getByTestId("screen-title").props.style);

beforeEach(() => mockBack.mockReset());

describe("the bar at the top of every screen", () => {
  it("starts the title the same distance down that the app used before", async () => {
    const view = await show(<ScreenTitle title="Чати" />);

    expect(barStyle(view).paddingTop).toBe(layout.screenTop);
  });

  it("shows no back arrow on a screen you cannot leave by going back", async () => {
    const view = await show(<ScreenTitle title="Чати" />);

    expect(view.queryByTestId("screen-back")).toBeNull();
  });

  it("draws the back arrow from the icon set", async () => {
    const view = await show(<ScreenTitle title="Новий чат" back />);

    expect(view.getByTestId("svg-icon-back")).toBeTruthy();
  });

  it("sets a screen you can leave in the compact title, and a top-level one in the large", async () => {
    const inner = await show(<ScreenTitle title="Заблоковані" back />);
    const top = await show(<ScreenTitle title="Чати" />);

    expect(StyleSheet.flatten(inner.getByText("Заблоковані").props.style).fontSize).toBe(type.entry);
    expect(StyleSheet.flatten(top.getByText("Чати").props.style).fontSize).toBe(type.screen);
  });

  it("goes back when asked to", async () => {
    const view = await show(<ScreenTitle title="Новий чат" back />);

    await fireEvent.press(view.getByTestId("screen-back"));

    expect(mockBack).toHaveBeenCalled();
  });

  it("swaps the arrow for a cross when it dismisses a mode rather than a screen", async () => {
    const dismiss = jest.fn();
    const view = await show(<ScreenTitle title="2" onClose={dismiss} />);

    expect(view.queryByTestId("screen-back")).toBeNull();
    await fireEvent.press(view.getByTestId("screen-close"));

    expect(dismiss).toHaveBeenCalled();
    expect(mockBack).not.toHaveBeenCalled();
  });

  it("keeps the selection bar at the same height as the title it replaces", async () => {
    const plain = await show(<ScreenTitle title="Чати" />);
    const selecting = await show(<ScreenTitle title="2" onClose={jest.fn()} />);

    expect(barStyle(selecting).paddingTop).toBe(barStyle(plain).paddingTop);
  });
});
