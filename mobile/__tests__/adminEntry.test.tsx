import { fireEvent, render } from "@testing-library/react-native";
import React from "react";
import { Platform } from "react-native";

let mockIsAdmin = false;
let mockManagesPeople = false;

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
      is_admin: mockIsAdmin,
      manages_people: mockManagesPeople,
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
import { STRINGS } from "@/i18n/strings";

const PEOPLE = STRINGS.admin_people.uk;
const COSTS = STRINGS.admin_usage.uk;
const APPOINT = STRINGS.admin_appoint.uk;
const CONTENT = STRINGS.admin_content_reports.uk;

beforeEach(() => {
  mockPush.mockClear();
  mockIsAdmin = false;
  mockManagesPeople = false;
  Platform.OS = "web";
});

describe("the way into the admin section", () => {
  it("is there for an administrator on the web", async () => {
    mockIsAdmin = true;
    mockManagesPeople = true;

    const view = await render(<SettingsScreen />);

    expect(view.queryByText(PEOPLE)).toBeTruthy();
  });

  it("leads to both screens, not only to the list of people", async () => {
    mockIsAdmin = true;

    const view = await render(<SettingsScreen />);

    expect(view.queryByText(COSTS)).toBeTruthy();
  });

  it("is not there for everybody else", async () => {
    const view = await render(<SettingsScreen />);

    expect(view.queryByText(PEOPLE)).toBeNull();
    expect(view.queryByText(COSTS)).toBeNull();
  });

  it("is not there on a phone, administrator or not", async () => {
    mockIsAdmin = true;
    mockManagesPeople = true;
    Platform.OS = "ios";

    const view = await render(<SettingsScreen />);

    expect(view.queryByText(PEOPLE)).toBeNull();
    expect(view.queryByText(COSTS)).toBeNull();
  });

  it("survives a session that has not loaded yet", async () => {
    mockIsAdmin = undefined as unknown as boolean;

    const view = await render(<SettingsScreen />);

    expect(view.queryByText(PEOPLE)).toBeNull();
  });

  it("has the message reports next to the translation reports, for an administrator on the web", async () => {
    mockIsAdmin = true;

    const view = await render(<SettingsScreen />);

    expect(view.queryByText(CONTENT)).toBeTruthy();
  });

  it("opens the message reports, not the translation ones, from its own row", async () => {
    mockIsAdmin = true;
    const view = await render(<SettingsScreen />);

    await fireEvent.press(view.getByText(CONTENT));

    expect(mockPush).toHaveBeenCalledWith("/admin/content-reports");
  });

  it("does not show the message reports to anyone else", async () => {
    const view = await render(<SettingsScreen />);

    expect(view.queryByText(CONTENT)).toBeNull();
  });
});

describe("while sign-up is open to everyone", () => {
  it("keeps the costs and the way to appoint an administrator", async () => {
    mockIsAdmin = true;

    const view = await render(<SettingsScreen />);

    expect(view.queryByText(COSTS)).toBeTruthy();
    expect(view.queryByText(APPOINT)).toBeTruthy();
  });

  it("does not offer the list of everyone's numbers", async () => {
    mockIsAdmin = true;

    const view = await render(<SettingsScreen />);

    expect(view.queryByText(PEOPLE)).toBeNull();
  });
});

it("puts the admin section after the account section", async () => {
  mockIsAdmin = true;

  const view = await render(<SettingsScreen />);
  const screen = JSON.stringify(view.toJSON());

  expect(screen.indexOf(STRINGS.admin_appoint.uk)).toBeGreaterThan(screen.indexOf("Видалити акаунт"));
});
