import { fireEvent, render, within } from "@testing-library/react-native";
import React from "react";

const mockPush = jest.fn();
jest.mock("expo-router", () => ({
  useRouter: () => ({ push: mockPush, replace: jest.fn(), canGoBack: () => true }),
}));

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({
    data: {
      id: "me",
      display_name: "Me",
      phone: "+380500000000",
      reading_language: "uk",
      realtime_translation_enabled: true,
    },
  }),
  useLogout: () => ({ mutate: jest.fn(), error: null }),
  useLogoutAll: () => ({ mutate: jest.fn(), error: null }),
  useDeleteAccount: () => ({ mutate: jest.fn(), error: null }),
  useUpdateProfile: () => ({ mutate: jest.fn(), error: null }),
}));

jest.mock("@/services/api", () => ({
  ...jest.requireActual("@/services/api"),
  apiFetch: jest.fn(async () => null),
}));

import SettingsScreen from "@/app/(app)/settings";

beforeEach(() => mockPush.mockClear());

it("has the list of people I blocked, in the account section", async () => {
  const view = await render(<SettingsScreen />);

  await fireEvent.press(within(view.getByTestId("settings-account")).getByText("Заблоковані"));

  expect(mockPush).toHaveBeenCalledWith("/blocked");
});
