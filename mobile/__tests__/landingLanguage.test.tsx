import { fireEvent, render, within } from "@testing-library/react-native";
import { StyleSheet } from "react-native";
import React from "react";

const mockPush = jest.fn();
let mockParams: Record<string, string> = {};

jest.mock("expo-router", () => ({
  useRouter: () => ({ push: mockPush, back: jest.fn(), replace: jest.fn(), canGoBack: () => true }),
  useLocalSearchParams: () => mockParams,
}));

jest.mock("react-native-safe-area-context", () => ({
  useSafeAreaInsets: () => ({ top: 0, bottom: 0, left: 0, right: 0 }),
}));

const mockPreferred = jest.fn(() => "uk");
const mockSetPreferred = jest.fn();
jest.mock("@/i18n/preferredLang", () => ({
  preferredLang: () => mockPreferred(),
  setPreferredLang: (lang: string) => mockSetPreferred(lang),
}));

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: null }),
  useUpdateProfile: () => ({ mutate: jest.fn(), isPending: false, error: null }),
}));

import WelcomeScreen from "@/app/(auth)/welcome";
import { STRINGS } from "@/i18n/strings";

beforeEach(() => {
  mockPush.mockClear();
  mockSetPreferred.mockClear();
  mockPreferred.mockReturnValue("uk");
  mockParams = {};
});

it("speaks the device's language, not English, before anyone has signed in", async () => {
  const { getByText, queryByText } = await render(<WelcomeScreen />);

  expect(getByText(STRINGS.action_continue_phone.uk)).toBeTruthy();
  expect(queryByText(STRINGS.action_continue_phone.en)).toBeNull();
});

it("has one way in, by phone number, for a new account and an old one alike", async () => {
  const { getByText } = await render(<WelcomeScreen />);

  await fireEvent.press(getByText(STRINGS.action_continue_phone.uk));

  expect(mockSetPreferred).toHaveBeenCalledWith("uk");
  expect(mockPush).toHaveBeenCalledWith("/(auth)/phone");
});

it("carries the chosen language on to sign-up", async () => {
  const { getByText } = await render(<WelcomeScreen />);
  await fireEvent.press(getByText(STRINGS.landing_other_language.uk));
  await fireEvent.press(getByText("🇬🇧  English"));

  expect(mockSetPreferred).toHaveBeenCalledWith("en");
  expect(mockPush).toHaveBeenCalledWith("/(auth)/phone");
});

it("shows the Verba logo, not a stock leaf", async () => {
  const { getByTestId, queryByTestId } = await render(<WelcomeScreen />);

  expect(getByTestId("app-logo").props.accessibilityLabel).toBe("Verba");
  expect(queryByTestId("icon-leaf")).toBeNull();
});

it("shows the app at work: a message read in my language, its original under it", async () => {
  const { getByTestId, getByText } = await render(<WelcomeScreen />);

  const demo = getByTestId("welcome-demo");
  expect(within(demo).getByText(STRINGS.welcome_demo_in.uk)).toBeTruthy();
  expect(within(demo).getByText("Wie war dein Wochenende?")).toBeTruthy();
  expect(within(demo).getByText("DE")).toBeTruthy();
  expect(getByText(STRINGS.welcome_demo_out.uk)).toBeTruthy();
});

it("puts the Verba name and tagline under the logo tile", async () => {
  const { getByText } = await render(<WelcomeScreen />);

  expect(getByText("Verba")).toBeTruthy();
  expect(getByText(STRINGS.welcome_tagline.uk)).toBeTruthy();
});

it("keeps the page in one centred column on a wide screen", async () => {
  const { getByTestId } = await render(<WelcomeScreen />);
  const column = getByTestId("welcome-column");

  expect(StyleSheet.flatten(column.props.style)).toMatchObject({ alignSelf: "center", maxWidth: 480 });
});
