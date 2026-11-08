import { fireEvent, render, waitFor } from "@testing-library/react-native";
import React from "react";

import { ApiError } from "@/services/api";

const mockReplace = jest.fn();
const mockBack = jest.fn();
const mockPush = jest.fn();
const mockLogout = jest.fn();
const mockLogoutAll = jest.fn();
const mockDelete = jest.fn();
let mockError: unknown = null;

jest.mock("expo-router", () => ({
  useRouter: () => ({ push: mockPush, replace: mockReplace, back: mockBack, canGoBack: () => true }),
}));

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({
    data: { id: "me", display_name: "Me", phone: "+380500000000", reading_language: "uk" },
  }),
  useLogout: () => ({ mutate: mockLogout, isPending: false, error: mockError }),
  useLogoutAll: () => ({ mutate: mockLogoutAll, isPending: false, error: mockError }),
  useDeleteAccount: () => ({ mutate: mockDelete, isPending: false, error: mockError }),
  useUpdateProfile: () => ({ mutate: jest.fn(), error: null }),
}));

jest.mock("@/services/notifications", () => ({
  unregisterPush: jest.fn(async () => {}),
  registerForPush: jest.fn(async () => {}),
  readNotificationPermission: jest.fn(async () => null),
}));

import DeleteAccountScreen from "@/app/account/delete";
import LogoutScreen from "@/app/account/logout";
import LogoutAllScreen from "@/app/account/logout-all";
import SettingsScreen from "@/app/(app)/settings";

beforeEach(() => {
  mockError = null;
  [mockReplace, mockBack, mockPush, mockLogout, mockLogoutAll, mockDelete].forEach((fn) => fn.mockClear());
});

describe.each([
  ["signing out", LogoutScreen, mockLogout, "Вийти", "Вийти з акаунту?"],
  ["signing out everywhere", LogoutAllScreen, mockLogoutAll, "Вийти на всіх пристроях", "Вийти з акаунту на всіх пристроях?"],
  ["deleting the account", DeleteAccountScreen, mockDelete, "Видалити акаунт", "Видалити акаунт назавжди?"],
])("the page for %s", (_name, Screen, mutate, action, question) => {
  it("asks first and does nothing until the red button is pressed", async () => {
    const view = await render(<Screen />);

    expect(view.getByText(question)).toBeTruthy();
    expect(mutate).not.toHaveBeenCalled();

    await fireEvent.press(view.getAllByText(action).slice(-1)[0]);

    await waitFor(() => expect(mutate).toHaveBeenCalledTimes(1));
  });

  it("does not act twice when the button is pressed again before the first press is done", async () => {
    const view = await render(<Screen />);
    const button = view.getAllByText(action).slice(-1)[0];

    await fireEvent.press(button);
    await fireEvent.press(button);

    await waitFor(() => expect(mutate).toHaveBeenCalledTimes(1));
  });

  it("goes back without doing anything on cancel", async () => {
    const view = await render(<Screen />);

    await fireEvent.press(view.getByText("Скасувати"));

    expect(mockBack).toHaveBeenCalled();
    expect(mutate).not.toHaveBeenCalled();
  });

  it("says so when the action did not go through", async () => {
    mockError = new ApiError(500, "server_error", "boom");

    const view = await render(<Screen />);

    expect(view.getByTestId("account-action-error")).toBeTruthy();
  });
});

it("opens these pages from the account group in settings", async () => {
  const view = await render(<SettingsScreen />);

  await fireEvent.press(view.getByText("Видалити акаунт"));
  await fireEvent.press(view.getByText("Вийти на всіх пристроях"));

  expect(mockPush).toHaveBeenCalledWith("/account/delete");
  expect(mockPush).toHaveBeenCalledWith("/account/logout-all");
});
