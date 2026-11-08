import { fireEvent, render } from "@testing-library/react-native";
import React from "react";
import { StyleSheet } from "react-native";

const mockUser = { id: "me", display_name: "Olena", phone: "+380671234567", reading_language: "uk" };
let mockSuccess = false;

jest.mock("expo-router", () => ({
  useRouter: () => ({ back: jest.fn(), replace: jest.fn(), canGoBack: () => true }),
}));

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: mockUser }),
  useUpdateProfile: () => ({
    mutate: jest.fn(),
    isPending: false,
    error: null,
    get isSuccess() {
      return mockSuccess;
    },
  }),
}));

import ProfileScreen from "@/app/(auth)/profile";

beforeEach(() => {
  mockSuccess = false;
});

it("confirms the name was saved", async () => {
  mockSuccess = true;
  const view = await render(<ProfileScreen />);

  expect(view.getByText("Збережено")).toBeTruthy();
});

it("takes the confirmation back once the name is edited again", async () => {
  mockSuccess = true;
  const view = await render(<ProfileScreen />);

  await fireEvent.changeText(view.getByDisplayValue("Olena"), "Olena K");

  expect(view.queryByTestId("profile-saved")).toBeNull();
});

it("says nothing before anything was saved", async () => {
  const view = await render(<ProfileScreen />);

  expect(view.queryByTestId("profile-saved")).toBeNull();
});

it("shows the phone number in a field that cannot be edited", async () => {
  const view = await render(<ProfileScreen />);

  expect(view.getByDisplayValue("+380 67 123 45 67").props.editable).toBe(false);
});

it("keeps the digits of the phone number left to right", async () => {
  const view = await render(<ProfileScreen />);

  const style = StyleSheet.flatten(view.getByDisplayValue("+380 67 123 45 67").props.style);

  expect(style.direction).toBe("ltr");
});
