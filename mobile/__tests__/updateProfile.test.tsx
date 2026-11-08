import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react-native";
import React from "react";

import { SESSION_KEY, useUpdateProfile } from "@/hooks/useAuth";
import { authService } from "@/services/auth";
import type { User } from "@/types/user";

jest.mock("@/services/auth", () => ({
  authService: { updateMe: jest.fn() },
}));
jest.mock("@/services/token", () => ({
  getToken: jest.fn(async () => "tok"),
  setToken: jest.fn(async () => {}),
  clearToken: jest.fn(async () => {}),
}));

const ME = {
  id: "me",
  display_name: "Test",
  reading_language: "uk",
  realtime_translation_enabled: true,
} as User;

let queryClient: QueryClient;

beforeEach(() => {
  queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { gcTime: 0 } },
  });
  queryClient.setQueryData(SESSION_KEY, ME);
});

afterEach(() => {
  queryClient.clear();
  queryClient.unmount();
});

const session = () => queryClient.getQueryData<User>(SESSION_KEY);

async function renderUpdate() {
  return renderHook(() => useUpdateProfile(), {
    wrapper: ({ children }: { children: React.ReactNode }) => (
      <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
    ),
  });
}

it("flips the session value immediately, before the server answers", async () => {
  let resolve!: (u: User) => void;
  (authService.updateMe as jest.Mock).mockReturnValue(new Promise((r) => (resolve = r)));
  const { result } = await renderUpdate();

  result.current.mutate({ realtime_translation_enabled: false });
  await waitFor(() => expect(session()?.realtime_translation_enabled).toBe(false));

  resolve({ ...ME, realtime_translation_enabled: false });
  await waitFor(() => expect(result.current.isSuccess).toBe(true));
  expect(session()?.realtime_translation_enabled).toBe(false);
});

it("rolls the value back when the server refuses", async () => {
  (authService.updateMe as jest.Mock).mockRejectedValue(new Error("500"));
  const { result } = await renderUpdate();

  result.current.mutate({ realtime_translation_enabled: false });
  await waitFor(() => expect(result.current.isError).toBe(true));

  expect(session()?.realtime_translation_enabled).toBe(true);
});

it("reloads the history once a new list of understood languages is saved", async () => {
  (authService.updateMe as jest.Mock).mockResolvedValue({ ...ME, understood_languages: ["pl"] });
  queryClient.setQueryData(["messages", "chat-1"], { pages: [], pageParams: [] });
  const { result } = await renderUpdate();

  result.current.mutate({ understood_languages: ["pl"] });
  await waitFor(() => expect(result.current.isSuccess).toBe(true));

  expect(queryClient.getQueryState(["messages", "chat-1"])?.isInvalidated).toBe(true);
});

it("reloads the history once a new reading language is saved", async () => {
  (authService.updateMe as jest.Mock).mockResolvedValue({ ...ME, reading_language: "pl" });
  queryClient.setQueryData(["messages", "chat-1"], { pages: [], pageParams: [] });
  const { result } = await renderUpdate();

  result.current.mutate({ reading_language: "pl" });
  await waitFor(() => expect(result.current.isSuccess).toBe(true));

  expect(queryClient.getQueryState(["messages", "chat-1"])?.isInvalidated).toBe(true);
});

it("leaves the history alone when something else is saved", async () => {
  (authService.updateMe as jest.Mock).mockResolvedValue({ ...ME, display_name: "New" });
  queryClient.setQueryData(["messages", "chat-1"], { pages: [], pageParams: [] });
  const { result } = await renderUpdate();

  result.current.mutate({ display_name: "New" });
  await waitFor(() => expect(result.current.isSuccess).toBe(true));

  expect(queryClient.getQueryState(["messages", "chat-1"])?.isInvalidated).toBe(false);
});
