import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react-native";
import React from "react";

import { SESSION_KEY, useLogout, useLogoutAll, useSession } from "@/hooks/useAuth";
import { ApiError } from "@/services/api";
import { CHATS_KEY } from "@/hooks/useChats";
import { messagesKey } from "@/hooks/useMessages";
import { authService } from "@/services/auth";

const calls: string[] = [];

jest.mock("@/services/auth", () => ({
  authService: { logoutAll: jest.fn(async () => calls.push("revoke")), getMe: jest.fn() },
}));
jest.mock("@/services/token", () => ({
  getToken: jest.fn(async () => "tok"),
  setToken: jest.fn(async () => {}),
  clearToken: jest.fn(async () => calls.push("clear")),
}));

let queryClient: QueryClient;

beforeEach(() => {
  calls.length = 0;
  queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { gcTime: 0 } },
  });
  queryClient.setQueryData(SESSION_KEY, { id: "me", display_name: "Me" });
});

afterEach(() => {
  queryClient.clear();
  queryClient.unmount();
});

async function renderLogoutAll() {
  return renderHook(() => useLogoutAll(), {
    wrapper: ({ children }: { children: React.ReactNode }) => (
      <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
    ),
  });
}

it("revokes on the server BEFORE clearing the local token, then drops the session", async () => {
  const { result } = await renderLogoutAll();

  result.current.mutate();
  await waitFor(() => expect(result.current.isSuccess).toBe(true));

  expect(calls).toEqual(["revoke", "clear"]);
  expect(queryClient.getQueryData(SESSION_KEY)).toBeNull();
});

it("keeps the session when the server refused — a local-only signout would lie", async () => {
  (authService.logoutAll as jest.Mock).mockRejectedValueOnce(new Error("503"));
  const { result } = await renderLogoutAll();

  result.current.mutate();
  await waitFor(() => expect(result.current.isError).toBe(true));

  expect(calls).not.toContain("clear");
  expect(queryClient.getQueryData(SESSION_KEY)).not.toBeNull();
});


describe("what the next person on this device can see", () => {
  function seedThisAccount() {
    queryClient.setQueryData(CHATS_KEY, [{ id: "chat-1" }]);
    queryClient.setQueryData(messagesKey("chat-1"), { pages: [], pageParams: [] });
  }

  it("signing out forgets this account's chats and messages", async () => {
    seedThisAccount();
    const { result } = await renderHook(() => useLogout(), {
      wrapper: ({ children }: { children: React.ReactNode }) => (
        <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
      ),
    });

    result.current.mutate();
    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(queryClient.getQueryData(SESSION_KEY)).toBeNull();
    expect(queryClient.getQueryData(CHATS_KEY)).toBeUndefined();
    expect(queryClient.getQueryData(messagesKey("chat-1"))).toBeUndefined();
  });

  it("still ends the session here when the server's own sign-out call fails", async () => {
    seedThisAccount();
    (authService.getMe as jest.Mock).mockRejectedValueOnce(new ApiError(401, "unauthorized", "x"));
    const { clearToken } = require("@/services/token") as { clearToken: jest.Mock };
    clearToken.mockRejectedValueOnce(new Error("logout endpoint down"));
    await renderHook(() => useSession(), {
      wrapper: ({ children }: { children: React.ReactNode }) => (
        <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
      ),
    });

    await queryClient.refetchQueries({ queryKey: SESSION_KEY });

    await waitFor(() => expect(queryClient.getQueryData(SESSION_KEY)).toBeNull());
    expect(queryClient.getQueryData(CHATS_KEY)).toBeUndefined();
  });

  it("a session the server no longer accepts forgets them too", async () => {
    seedThisAccount();
    (authService.getMe as jest.Mock).mockRejectedValueOnce(new ApiError(401, "unauthorized", "x"));
    await renderHook(() => useSession(), {
      wrapper: ({ children }: { children: React.ReactNode }) => (
        <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
      ),
    });

    await queryClient.refetchQueries({ queryKey: SESSION_KEY });

    await waitFor(() => expect(queryClient.getQueryData(SESSION_KEY)).toBeNull());
    expect(queryClient.getQueryData(CHATS_KEY)).toBeUndefined();
    expect(queryClient.getQueryData(messagesKey("chat-1"))).toBeUndefined();
  });

  it("signing out everywhere forgets them too", async () => {
    seedThisAccount();
    const { result } = await renderLogoutAll();

    result.current.mutate();
    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(queryClient.getQueryData(CHATS_KEY)).toBeUndefined();
    expect(queryClient.getQueryData(messagesKey("chat-1"))).toBeUndefined();
  });
});
