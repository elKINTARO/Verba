import { fireEvent, render } from "@testing-library/react-native";
import React from "react";

const mockPush = jest.fn();
let mockLanguages: string[];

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
      understood_languages: mockLanguages,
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

beforeEach(() => {
  mockPush.mockClear();
  mockLanguages = [];
});

it("opens the languages I understand", async () => {
  const view = await render(<SettingsScreen />);

  await fireEvent.press(view.getByText("Мови, які я розумію"));

  expect(mockPush).toHaveBeenCalledWith("/understood-languages");
});

it("shows only the reading flag while the list is empty", async () => {
  const view = await render(<SettingsScreen />);

  expect(view.getByText("🇺🇦")).toBeTruthy();
});

it("shows the reading flag and the codes of a short list", async () => {
  mockLanguages = ["pl", "en"];

  const view = await render(<SettingsScreen />);

  expect(view.getByText("🇺🇦 + PL, EN")).toBeTruthy();
});

it("shortens a long list to three codes and a count", async () => {
  mockLanguages = ["pl", "en", "fr", "de", "es"];

  const view = await render(<SettingsScreen />);

  expect(view.getByText("🇺🇦 + PL, EN, FR +2")).toBeTruthy();
});
