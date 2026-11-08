import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render } from "@testing-library/react-native";
import React from "react";

jest.mock("expo-router", () => ({ useRouter: () => ({ push: jest.fn() }) }));

jest.mock("react-native-safe-area-context", () => ({
  useSafeAreaInsets: () => ({ top: 0, bottom: 0, left: 0, right: 0 }),
}));

const mockRequestCode = jest.fn(async (_phone: string, _language: string) => null);
jest.mock("@/services/auth", () => ({
  authService: {
    requestPhoneCode: (phone: string, language: string) => mockRequestCode(phone, language),
  },
}));

const mockPreferred = jest.fn(() => "uk");
jest.mock("@/i18n/preferredLang", () => ({
  preferredLang: () => mockPreferred(),
  setPreferredLang: jest.fn(),
}));

jest.mock("@/i18n/useT", () => ({
  useT: () => (key: string) => key,
  useUiLang: () => "en",
}));

import PhoneScreen from "@/app/(auth)/phone";

let client: QueryClient | null = null;

async function renderScreen() {
  client = new QueryClient({ defaultOptions: { mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <PhoneScreen />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  mockRequestCode.mockClear();
  mockPreferred.mockReturnValue("uk");
});

afterEach(() => {
  client?.clear();
  client = null;
});

it("asks for the code in the language the interface is in", async () => {
  const view = await renderScreen();

  await act(async () => fireEvent.changeText(view.getByTestId("phone-input"), "671234567"));
  await act(async () => fireEvent.press(view.getByText("action_get_code")));

  expect(mockRequestCode).toHaveBeenCalledWith("+380671234567", "uk");
});

it("follows a different language, rather than a value fixed at build time", async () => {
  mockPreferred.mockReturnValue("nl");
  const view = await renderScreen();

  await act(async () => fireEvent.changeText(view.getByTestId("phone-input"), "671234567"));
  await act(async () => fireEvent.press(view.getByText("action_get_code")));

  expect(mockRequestCode.mock.calls[0][1]).toBe("nl");
});

it("reads the language when the code is asked for, not when the screen renders", async () => {
  const view = await renderScreen();
  mockPreferred.mockReturnValue("de");

  await act(async () => fireEvent.changeText(view.getByTestId("phone-input"), "671234567"));
  await act(async () => fireEvent.press(view.getByText("action_get_code")));

  expect(mockRequestCode.mock.calls[0][1]).toBe("de");
});
