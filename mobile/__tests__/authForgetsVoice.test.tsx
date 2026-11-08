import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react-native";
import React from "react";

const mockForget = jest.fn();

jest.mock("@/services/voicePlayback", () => ({ forgetVoiceCache: () => mockForget() }));
jest.mock("@/services/auth", () => ({
  authService: { deleteAccount: jest.fn(async () => {}), getMe: jest.fn() },
}));
jest.mock("@/services/token", () => ({
  getToken: jest.fn(async () => "tok"),
  setToken: jest.fn(async () => {}),
  clearToken: jest.fn(async () => {}),
}));

import { forgetSession, useDeleteAccount } from "@/hooks/useAuth";

beforeEach(() => mockForget.mockClear());

it("drops the downloaded voice messages when the person signs out", () => {
  const client = new QueryClient();

  forgetSession(client);

  expect(mockForget).toHaveBeenCalledTimes(1);
});

it("drops them when the account is deleted", async () => {
  const client = new QueryClient();
  const { result } = await renderHook(() => useDeleteAccount(), {
    wrapper: ({ children }: { children: React.ReactNode }) => (
      <QueryClientProvider client={client}>{children}</QueryClientProvider>
    ),
  });

  await act(async () => void result.current.mutate());

  await waitFor(() => expect(mockForget).toHaveBeenCalledTimes(1));
});
