import { render } from "@testing-library/react-native";
import React from "react";

jest.mock("expo-router", () => ({
  useRouter: () => ({ push: jest.fn(), replace: jest.fn(), canGoBack: () => true }),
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

jest.mock("@/services/notifications", () => ({
  unregisterPush: jest.fn(async () => {}),
  registerForPush: jest.fn(async () => {}),
  readNotificationPermission: jest.fn(async () => null),
}));

import SettingsScreen from "@/app/(app)/settings";

it("shows which version is installed, in text a tester can copy into a report", async () => {
  const view = await render(<SettingsScreen />);

  const version = view.getByTestId("app-version");
  expect(version.props.children).toMatch(/^Verba\b/);
  expect(version.props.selectable).toBe(true);
});

it("shows the phone number grouped, the way the code screen does", async () => {
  const view = await render(<SettingsScreen />);

  expect(view.getByText("+380 50 000 00 00")).toBeTruthy();
});
