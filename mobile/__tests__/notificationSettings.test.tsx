import { act, fireEvent, render, waitFor, within } from "@testing-library/react-native";
import * as Notifications from "expo-notifications";
import React from "react";
import { AppState, Linking } from "react-native";

import { apiFetch } from "@/services/api";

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

jest.mock("@/services/api", () => ({
  ...jest.requireActual("@/services/api"),
  apiFetch: jest.fn(async () => null),
}));

import SettingsScreen from "@/app/(app)/settings";

const perms = Notifications.getPermissionsAsync as jest.Mock;
const request = Notifications.requestPermissionsAsync as jest.Mock;
const mockedFetch = apiFetch as jest.Mock;
let openSettings: jest.SpyInstance;
let foreground: ((state: string) => void) | null = null;
let appState: jest.SpyInstance;

const deviceRegistrations = () =>
  mockedFetch.mock.calls.filter(([path, init]) => path === "/devices" && init.method === "POST");

beforeEach(() => {
  mockedFetch.mockClear();
  request.mockReset();
  perms.mockResolvedValue({ granted: false, canAskAgain: false });
  openSettings = jest.spyOn(Linking, "openSettings").mockResolvedValue(undefined);
  appState = jest.spyOn(AppState, "addEventListener").mockImplementation(((
    _event: string,
    listener: (state: string) => void,
  ) => {
    foreground = listener;
    return { remove: jest.fn() };
  }) as never);
});

afterEach(() => {
  openSettings.mockRestore();
  appState.mockRestore();
  foreground = null;
  perms.mockResolvedValue({ granted: true });
  request.mockResolvedValue({ granted: true });
});

it("tells someone who refused notifications where to turn them back on", async () => {
  const view = await render(<SettingsScreen />);

  expect(await view.findByText(/Натисніть, щоб не пропускати/)).toBeTruthy();
  fireEvent.press(view.getByText("Сповіщення"));

  await waitFor(() => expect(openSettings).toHaveBeenCalledTimes(1));
  expect(request).not.toHaveBeenCalled();
});

it("asks again in place when the system still lets the app ask", async () => {
  perms.mockResolvedValue({ granted: false, canAskAgain: true });
  request.mockImplementation(async () => {
    perms.mockResolvedValue({ granted: true, canAskAgain: true });
    return { granted: true };
  });
  const view = await render(<SettingsScreen />);

  fireEvent.press(await view.findByText("Сповіщення"));

  expect(await view.findByText("Увімкнено")).toBeTruthy();
  expect(openSettings).not.toHaveBeenCalled();
  expect(deviceRegistrations()).toHaveLength(1);
});

it("registers the phone for pushes as soon as they come back from turning them on", async () => {
  const view = await render(<SettingsScreen />);
  await view.findByText(/Натисніть, щоб не пропускати/);

  perms.mockResolvedValue({ granted: true, canAskAgain: true });
  await act(async () => foreground?.("active"));

  expect(await view.findByText("Увімкнено")).toBeTruthy();
  await waitFor(() => expect(deviceRegistrations()).toHaveLength(1));
});

it("does not register again every time the app comes forward", async () => {
  perms.mockResolvedValue({ granted: true, canAskAgain: true });
  const view = await render(<SettingsScreen />);
  await view.findByText("Увімкнено");

  await act(async () => foreground?.("active"));

  expect(deviceRegistrations()).toHaveLength(0);
});

it("keeps signing out and deleting the account apart from the appearance", async () => {
  const view = await render(<SettingsScreen />);
  const account = view.getByTestId("settings-account");

  expect(within(account).getByText("Видалити акаунт")).toBeTruthy();
  expect(within(account).queryByText("Сповіщення")).toBeNull();
  expect(within(view.getByTestId("settings-general")).queryByText("Видалити акаунт")).toBeNull();
});
