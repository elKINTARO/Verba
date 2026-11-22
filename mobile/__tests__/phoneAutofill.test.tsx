import { act, fireEvent, render } from "@testing-library/react-native";
import React from "react";

const mockPush = jest.fn();
jest.mock("expo-router", () => ({
  useRouter: () => ({ push: mockPush }),
}));

jest.mock("react-native-safe-area-context", () => ({
  useSafeAreaInsets: () => ({ top: 0, bottom: 0, left: 0, right: 0 }),
}));

const mockMutate = jest.fn();
jest.mock("@/hooks/useAuth", () => ({
  useRequestPhoneCode: () => ({ mutate: mockMutate, isPending: false, error: null }),
}));

jest.mock("@/i18n/useT", () => ({
  useT: () => (key: string) => key,
  useUiLang: () => "en",
}));

import PhoneScreen from "@/app/(auth)/phone";

const AUTOFILLED = "+33766067844";

beforeEach(() => {
  mockPush.mockClear();
  mockMutate.mockClear();
});

const type = (input: unknown, text: string) =>
  act(async () => fireEvent.changeText(input as never, text));
const press = (button: unknown) => act(async () => fireEvent.press(button as never));

it("sends the autofilled number once, not with the country code twice", async () => {
  const { getByTestId, getByText } = await render(<PhoneScreen />);

  await type(getByTestId("phone-input"), AUTOFILLED);
  await act(async () => {
    fireEvent.press(getByText("action_get_code"));
  });

  expect(mockMutate.mock.calls[0][0]).toBe(AUTOFILLED);
});

it("moves the picker to the autofilled number's country", async () => {
  const { getByTestId, getByText } = await render(<PhoneScreen />);
  expect(getByText("+380")).toBeTruthy();

  await type(getByTestId("phone-input"), AUTOFILLED);

  expect(getByText("+33")).toBeTruthy();
});

it("shows the national part only, the way the field is meant to read", async () => {
  const { getByTestId } = await render(<PhoneScreen />);

  await type(getByTestId("phone-input"), AUTOFILLED);

  expect(getByTestId("phone-input").props.value).toBe("7 66 06 78 44");
});

it("still enables Continue — the length check counts national digits", async () => {
  const { getByTestId, getByText } = await render(<PhoneScreen />);

  await type(getByTestId("phone-input"), AUTOFILLED);
  await act(async () => {
    fireEvent.press(getByText("action_get_code"));
  });

  expect(mockMutate).toHaveBeenCalled();
});

it("drops the trunk prefix from a number typed the way people write it", async () => {
  const { getByTestId, getByText } = await render(<PhoneScreen />);

  await type(getByTestId("phone-input"), "067 123 45 67");
  await press(getByText("action_get_code"));

  expect(mockMutate.mock.calls[0][0]).toBe("+380671234567");
});

it("leaves a hand-typed national number exactly as typed", async () => {
  const { getByTestId, getByText } = await render(<PhoneScreen />);

  await type(getByTestId("phone-input"), "67 123 45 67");
  await act(async () => {
    fireEvent.press(getByText("action_get_code"));
  });

  expect(mockMutate.mock.calls[0][0]).toBe("+380671234567");
});

it("opens on the big title over the soft backdrop, with no icon tile", async () => {
  const { getByRole, getByTestId, queryByTestId } = await render(<PhoneScreen />);

  expect(getByRole("header").props.children).toBe("phone_title");
  expect(getByTestId("onboarding-backdrop", { includeHiddenElements: true })).toBeTruthy();
  expect(queryByTestId("icon-hero-tile")).toBeNull();
});
