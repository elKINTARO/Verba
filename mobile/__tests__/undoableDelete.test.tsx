import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react-native";
import React from "react";

import { CHATS_KEY, useUndoableDeleteChat } from "@/hooks/useChats";
import { chatsService } from "@/services/chats";

jest.mock("@/services/chats", () => ({
  chatsService: { remove: jest.fn(async () => ({})) },
}));

const WINDOW = 50;

let queryClient: QueryClient;

beforeEach(() => {
  (chatsService.remove as jest.Mock).mockClear();
  queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { gcTime: 0 } },
  });
});

afterEach(() => {
  queryClient.clear();
  queryClient.unmount();
});

async function render(windowMs = WINDOW) {
  return renderHook(() => useUndoableDeleteChat(windowMs), {
    wrapper: ({ children }: { children: React.ReactNode }) => (
      <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
    ),
  });
}

it("fires the real delete only after the undo window elapses", async () => {
  const { result } = await render();

  result.current.schedule(["c1"], "everyone");
  expect(chatsService.remove).not.toHaveBeenCalled();

  await waitFor(() => expect(chatsService.remove).toHaveBeenCalledWith("c1", "everyone"));
});

it("keeps the chat out of the list while the server is still deleting it", async () => {
  (chatsService.remove as jest.Mock).mockImplementationOnce(() => new Promise(() => {}));
  queryClient.setQueryData(CHATS_KEY, [{ id: "c1" }, { id: "c2" }]);
  const { result } = await render();

  result.current.schedule(["c1"], "me");
  await waitFor(() => expect(result.current.pendingIds).toEqual(["c1"]));
  await waitFor(() => expect(result.current.pendingIds).toEqual([]));

  expect(queryClient.getQueryData(CHATS_KEY)).toEqual([{ id: "c2" }]);
  await waitFor(() => expect(chatsService.remove).toHaveBeenCalled());
  expect(queryClient.getQueryData(CHATS_KEY)).toEqual([{ id: "c2" }]);
});

it("carries the scope through, so 'for me' commits as a 'me' delete", async () => {
  const { result } = await render();

  result.current.schedule(["c1"], "me");

  await waitFor(() => expect(chatsService.remove).toHaveBeenCalledWith("c1", "me"));
});

it("undo within the window cancels the delete entirely", async () => {
  const { result } = await render();

  result.current.schedule(["c1"], "everyone");
  result.current.undo();

  await new Promise((r) => setTimeout(r, WINDOW * 3));
  expect(chatsService.remove).not.toHaveBeenCalled();
});

it("flushes the pending delete on unmount so navigating away still applies it", async () => {
  const { result, unmount } = await render(100_000);

  result.current.schedule(["c1", "c2"], "everyone");
  unmount();

  await waitFor(() => {
    expect(chatsService.remove).toHaveBeenCalledWith("c1", "everyone");
    expect(chatsService.remove).toHaveBeenCalledWith("c2", "everyone");
  });
});
