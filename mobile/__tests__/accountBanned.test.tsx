import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render } from "@testing-library/react-native";
import React from "react";
import { Linking } from "react-native";

jest.mock("@/services/config", () => ({
  ...jest.requireActual("@/services/config"),
  SUPPORT_EMAIL: "help@verba.example",
}));

jest.mock("@/hooks/useAuth", () => ({
  ...jest.requireActual("@/hooks/useAuth"),
  useSession: () => ({ data: { id: "u1", reading_language: "uk" } }),
}));

const mockClearToken = jest.fn(async () => {});
jest.mock("@/services/token", () => ({
  getToken: jest.fn(async () => "a-token"),
  setToken: jest.fn(async () => {}),
  clearToken: () => mockClearToken(),
}));

import { BannedScreen } from "@/components/BannedScreen";
import { SESSION_KEY } from "@/hooks/useAuth";
import { ApiError, apiFetch, isBannedError, retryOnce } from "@/services/api";
import { clearBanned, isBanned } from "@/services/banned";

beforeEach(() => {
  clearBanned();
  mockClearToken.mockClear();
  (global as { fetch: unknown }).fetch = jest.fn();
});

function answer(status: number, code: string) {
  (global as { fetch: unknown }).fetch = jest.fn(async () => ({
    ok: false,
    status,
    json: async () => ({ error: { code, message: "no" } }),
  }));
}

it("recognises only a 403 that says the account is banned", () => {
  expect(isBannedError(new ApiError(403, "account_banned", "x"))).toBe(true);
  expect(isBannedError(new ApiError(403, "forbidden", "x"))).toBe(false);
  expect(isBannedError(new ApiError(401, "account_banned", "x"))).toBe(false);
  expect(isBannedError(new Error("x"))).toBe(false);
});

it("retries a failed request once, as before, but never one that says the account is banned", () => {
  expect(retryOnce(0, new Error("network"))).toBe(true);
  expect(retryOnce(1, new Error("network"))).toBe(false);
  expect(retryOnce(0, new ApiError(403, "account_banned", "x"))).toBe(false);
});

it("marks the app as banned whichever request got the answer", async () => {
  answer(403, "account_banned");

  await expect(apiFetch("/chats", { auth: true })).rejects.toBeInstanceOf(ApiError);

  expect(isBanned()).toBe(true);
});

it("does not call someone banned because one request was forbidden", async () => {
  answer(403, "forbidden");

  await expect(apiFetch("/admin/users", { auth: true })).rejects.toBeInstanceOf(ApiError);

  expect(isBanned()).toBe(false);
});

it("is not fooled by an ordinary wrong code at sign-in", async () => {
  answer(401, "unauthorized");

  await expect(apiFetch("/auth/phone/verify")).rejects.toBeInstanceOf(ApiError);

  expect(isBanned()).toBe(false);
});

describe("the blocked-account screen", () => {
  const open = async (client = new QueryClient()) => ({
    client,
    view: await render(
      <QueryClientProvider client={client}>
        <BannedScreen />
      </QueryClientProvider>,
    ),
  });

  it("says the account is blocked and why", async () => {
    const { view } = await open();

    expect(view.queryByText("Ваш акаунт заблоковано")).not.toBeNull();
    expect(view.queryByText("Акаунт заблоковано за порушення правил.")).not.toBeNull();
  });

  it("gives the address to write to, and opens the mail app on it", async () => {
    const link = jest.spyOn(Linking, "openURL").mockResolvedValue(true);
    const { view } = await open();

    expect(view.queryByText("Якщо це помилка, напишіть нам: help@verba.example")).not.toBeNull();
    await fireEvent.press(view.getByTestId("banned-contact"));

    expect(link).toHaveBeenCalledWith("mailto:help@verba.example");
    link.mockRestore();
  });

  it("stays on the screen and says so when signing out did not work, instead of pretending", async () => {
    answer(403, "account_banned");
    await apiFetch("/chats").catch(() => {});
    mockClearToken.mockRejectedValueOnce(new Error("offline"));
    const client = new QueryClient();
    client.setQueryData(SESSION_KEY, { id: "u1" });
    const { view } = await open(client);

    await act(async () => {
      await fireEvent.press(view.getByText("Вийти"));
    });

    expect(view.queryByTestId("banned-error")).not.toBeNull();
    expect(client.getQueryData(SESSION_KEY)).toEqual({ id: "u1" });
    expect(isBanned()).toBe(true);
  });

  it("signs out on the button, forgetting the session and the ban flag", async () => {
    answer(403, "account_banned");
    await apiFetch("/chats").catch(() => {});
    const client = new QueryClient();
    client.setQueryData(SESSION_KEY, { id: "u1" });
    const { view } = await open(client);

    await act(async () => {
      await fireEvent.press(view.getByText("Вийти"));
    });

    expect(mockClearToken).toHaveBeenCalled();
    expect(client.getQueryData(SESSION_KEY)).toBeNull();
    expect(isBanned()).toBe(false);
  });
});
