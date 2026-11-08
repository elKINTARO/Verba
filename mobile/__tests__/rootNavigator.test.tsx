import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, userEvent, waitFor } from "@testing-library/react-native";
import React from "react";
import { Platform } from "react-native";

import { RootNavigator } from "@/app/_layout";

const mockReplace = jest.fn();
let mockSegments: string[] = ["(auth)"];
jest.mock("expo-router", () => {
  const { View } = require("react-native");
  const R = require("react");
  return {
    Stack: () => R.createElement(View, { testID: "app-stack" }),
    useRouter: () => ({ replace: mockReplace }),
    useSegments: () => mockSegments,
  };
});
jest.mock("expo-status-bar", () => ({ StatusBar: () => null }));
const mockSocket = jest.fn();
jest.mock("@/hooks/useChatSocket", () => ({ useChatSocket: () => mockSocket() }));

const mockGetMe = jest.fn();
jest.mock("@/services/auth", () => ({ authService: { getMe: () => mockGetMe() } }));
jest.mock("@/services/token", () => ({
  getToken: jest.fn(async () => "a-token"),
  clearToken: jest.fn(async () => {}),
  setToken: jest.fn(async () => {}),
}));

const mockApplyDirection = jest.fn();
jest.mock("@/services/layoutDirection", () => ({
  ...jest.requireActual("@/services/layoutDirection"),
  applyLayoutDirection: (lang: string) => mockApplyDirection(lang),
}));

import { clearBanned, markBanned } from "@/services/banned";
import { getToken } from "@/services/token";

let active: QueryClient | null = null;

const realOS = Platform.OS;

beforeEach(() => {
  mockGetMe.mockReset();
  mockSocket.mockClear();
  mockReplace.mockReset();
  mockApplyDirection.mockReset();
  mockSegments = ["(auth)"];
  Object.defineProperty(Platform, "OS", { value: realOS, configurable: true });
});

afterEach(() => {
  active?.clear();
  active?.unmount();
  active = null;
});

async function renderApp() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  active = client;
  const view = await render(
    <QueryClientProvider client={client}>
      <RootNavigator />
    </QueryClientProvider>,
  );
  return { ...view, client };
}

it("offers a retry when the session fetch fails, and recovers on press", async () => {
  mockGetMe.mockRejectedValueOnce(new Error("network down"));
  const app = await renderApp();

  const retry = await app.findByText("Try again");
  expect(retry).toBeTruthy();

  mockGetMe.mockResolvedValueOnce({
    id: "u1",
    display_name: "Ada",
    reading_language: "en",
    realtime_translation_enabled: true,
    avatar_url: null,
  });
  await userEvent.press(retry);

  await app.findByTestId("app-stack");
  expect(app.queryByText("Try again")).toBeNull();

});

describe("where a signed-out visitor is sent", () => {
  beforeEach(() => {
    mockSegments = ["(app)"];
    (getToken as jest.Mock).mockResolvedValue(null);
  });

  afterEach(() => {
    (getToken as jest.Mock).mockResolvedValue("a-token");
  });

  it("shows the web visitor the landing page first", async () => {
    Object.defineProperty(Platform, "OS", { value: "web", configurable: true });
    await renderApp();

    await waitFor(() => expect(mockReplace).toHaveBeenCalledWith("/(auth)/welcome"));
  });

  it("sends a phone straight to sign-in, where the store listing already explained it", async () => {
    Object.defineProperty(Platform, "OS", { value: "ios", configurable: true });
    await renderApp();

    await waitFor(() => expect(mockReplace).toHaveBeenCalledWith("/(auth)/phone"));
  });
});

describe("asking for gender once", () => {
  const person = (fields: Record<string, unknown>) => ({
    id: "u1",
    display_name: "Ada",
    reading_language: "en",
    realtime_translation_enabled: true,
    avatar_url: null,
    ...fields,
  });

  beforeEach(() => {
    mockSegments = ["(app)"];
  });

  it("sends someone who was never asked to the question", async () => {
    mockGetMe.mockResolvedValue(person({ gender: null }));

    await renderApp();

    await waitFor(() => expect(mockReplace).toHaveBeenCalledWith("/(auth)/gender"));
  });

  it.each(["male", "female", "unspecified"])("leaves someone who answered %s alone", async (gender) => {
    mockGetMe.mockResolvedValue(person({ gender }));

    const app = await renderApp();

    await app.findByTestId("app-stack");
    expect(mockReplace).not.toHaveBeenCalled();
  });

  it("does not trap anyone behind a server that has never heard of the field", async () => {
    mockGetMe.mockResolvedValue(person({}));

    const app = await renderApp();

    await app.findByTestId("app-stack");
    expect(mockReplace).not.toHaveBeenCalled();
  });

  it("asks for a name before it asks for anything else", async () => {
    mockGetMe.mockResolvedValue(person({ display_name: "", gender: null }));

    await renderApp();

    await waitFor(() => expect(mockReplace).toHaveBeenCalledWith("/(auth)/about"));
    expect(mockReplace).not.toHaveBeenCalledWith("/(auth)/gender");
  });
});


describe("turning the app to the account's language direction", () => {
  const arabic = {
    id: "u1",
    display_name: "Ada",
    reading_language: "ar",
    realtime_translation_enabled: true,
    avatar_url: null,
    gender: "female",
  };

  it.each(["welcome", "phone", "verify"])(
    "waits while someone is still on %s, so a reload cannot strand them on a spent code",
    async (screen) => {
      mockSegments = ["(auth)", screen];
      mockGetMe.mockResolvedValue(arabic);

      const app = await renderApp();

      await app.findByTestId("app-stack");
      expect(mockApplyDirection).not.toHaveBeenCalled();
    },
  );

  it("still turns the landing page for someone signed out", async () => {
    mockSegments = ["(auth)", "welcome"];
    mockGetMe.mockResolvedValue(null);

    await renderApp();

    await waitFor(() => expect(mockApplyDirection).toHaveBeenCalled());
  });

  it("turns once sign-in has led them into the app", async () => {
    mockSegments = ["(app)"];
    mockGetMe.mockResolvedValue(arabic);

    await renderApp();

    await waitFor(() => expect(mockApplyDirection).toHaveBeenCalledWith("ar"));
  });

  it("turns on the onboarding steps after the code too", async () => {
    mockSegments = ["(auth)", "name"];
    mockGetMe.mockResolvedValue(arabic);

    await renderApp();

    await waitFor(() => expect(mockApplyDirection).toHaveBeenCalledWith("ar"));
  });
});

describe("an account an administrator banned", () => {
  afterEach(() => clearBanned());

  it("shows the blocked-account screen instead of the app, and does not offer a retry", async () => {
    mockSegments = ["(app)"];
    mockGetMe.mockResolvedValue({
      id: "u1",
      display_name: "Ada",
      reading_language: "en",
      realtime_translation_enabled: true,
      avatar_url: null,
      gender: "female",
    });
    const app = await renderApp();
    await app.findByTestId("app-stack");

    await act(async () => markBanned());

    expect(app.queryByTestId("banned-screen")).not.toBeNull();
    expect(app.queryByTestId("app-stack")).toBeNull();
    expect(app.queryByText("Try again")).toBeNull();
  });

  it("shows it even when the first thing that failed was the session request", async () => {
    mockGetMe.mockImplementation(async () => {
      markBanned();
      throw new Error("banned");
    });

    const app = await renderApp();

    await waitFor(() => expect(app.queryByTestId("banned-screen")).not.toBeNull());
    expect(app.queryByText("Try again")).toBeNull();
  });

  it("keeps the live connection off while the screen is up", async () => {
    markBanned();

    const app = await renderApp();

    expect(app.queryByTestId("banned-screen")).not.toBeNull();
    expect(mockSocket).not.toHaveBeenCalled();
  });
});
