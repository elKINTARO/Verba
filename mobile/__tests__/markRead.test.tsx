import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react-native";
import React from "react";

const mockMarkRead = jest.fn();
jest.mock("@/services/chats", () => ({
  chatsService: { markRead: (chatId: string) => mockMarkRead(chatId) },
}));

import { CHATS_KEY, useMarkRead } from "@/hooks/useChats";
import type { Chat } from "@/types/chat";

const chat = (id: string, unread: number) =>
  ({ id, type: "direct", title: null, participants: [], unread_count: unread }) as unknown as Chat;

let client: QueryClient;

beforeEach(() => {
  mockMarkRead.mockReset().mockResolvedValue(null);
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  client.setQueryData<Chat[]>(CHATS_KEY, [chat("c1", 3), chat("c2", 5)]);
});

afterEach(() => client.clear());

const wrapper = ({ children }: { children: React.ReactNode }) => (
  <QueryClientProvider client={client}>{children}</QueryClientProvider>
);

const badges = () =>
  Object.fromEntries(
    (client.getQueryData<Chat[]>(CHATS_KEY) ?? []).map((c) => [c.id, c.unread_count]),
  );

describe("marking a chat read", () => {
  it("clears that chat's badge and leaves the others alone", async () => {
    const { result } = await renderHook(() => useMarkRead(), { wrapper });

    result.current.mutate("c1");

    await waitFor(() => expect(badges()).toEqual({ c1: 0, c2: 5 }));
  });

  it("does not reload the chat list to learn what it just decided", async () => {
    const refetch = jest.spyOn(client, "invalidateQueries");
    const { result } = await renderHook(() => useMarkRead(), { wrapper });

    result.current.mutate("c1");

    await waitFor(() => expect(mockMarkRead).toHaveBeenCalledWith("c1"));
    expect(refetch).not.toHaveBeenCalled();
  });

  it("stays cheap under a burst — one message in, one request out, no reloads", async () => {
    const refetch = jest.spyOn(client, "invalidateQueries");
    const { result } = await renderHook(() => useMarkRead(), { wrapper });

    for (let i = 0; i < 5; i += 1) result.current.mutate("c1");

    await waitFor(() => expect(mockMarkRead).toHaveBeenCalledTimes(5));
    expect(refetch).not.toHaveBeenCalled();
    expect(badges()).toEqual({ c1: 0, c2: 5 });
  });
});
