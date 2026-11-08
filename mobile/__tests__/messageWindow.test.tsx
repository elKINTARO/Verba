import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react-native";
import React from "react";

import { messagesKey, messagesWindowKey, useMessages } from "@/hooks/useMessages";
import { messagesService } from "@/services/messages";
import type { MessagePage } from "@/types/chat";

jest.mock("@/services/messages", () => ({ messagesService: { list: jest.fn() } }));

const list = messagesService.list as jest.Mock;

function page(over: Partial<MessagePage> = {}): MessagePage {
  return { messages: [], events: [], next_cursor: null, ...over };
}

let client: QueryClient;

beforeEach(() => {
  list.mockReset();
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
});

afterEach(() => client.clear());

async function open(chatId: string, around?: string) {
  return renderHook(() => useMessages(chatId, around), {
    wrapper: ({ children }: { children: React.ReactNode }) => (
      <QueryClientProvider client={client}>{children}</QueryClientProvider>
    ),
  });
}

it("asks for the plain tail of the conversation when there is no anchor", async () => {
  list.mockResolvedValue(page());

  const { result } = await open("c1");

  await waitFor(() => expect(result.current.isSuccess).toBe(true));
  expect(list).toHaveBeenCalledWith("c1", {});
});

it("asks for a window around the message it was sent to", async () => {
  list.mockResolvedValue(page({ prev_cursor: "newer-1", next_cursor: "older-1" }));

  const { result } = await open("c1", "msg-7");

  await waitFor(() => expect(result.current.isSuccess).toBe(true));
  expect(list).toHaveBeenCalledWith("c1", { around: "msg-7" });
});

it("caches a window apart from the live conversation, so neither overwrites the other", async () => {
  list.mockResolvedValue(page({ prev_cursor: "newer-1", next_cursor: "older-1" }));

  const { result } = await open("c1", "msg-7");
  await waitFor(() => expect(result.current.isSuccess).toBe(true));

  expect(client.getQueryData(messagesWindowKey("c1", "msg-7"))).toBeDefined();
  expect(client.getQueryData(messagesKey("c1"))).toBeUndefined();
});

it("still lives under the messages prefix, so a reconnect invalidates it too", () => {
  expect(messagesWindowKey("c1", "msg-7").slice(0, 2)).toEqual(messagesKey("c1"));
});

it("can walk older out of a window, the way the normal history does", async () => {
  list.mockResolvedValue(page({ prev_cursor: "newer-1", next_cursor: "older-1" }));
  const { result } = await open("c1", "msg-7");
  await waitFor(() => expect(result.current.hasNextPage).toBe(true));

  list.mockResolvedValue(page({ next_cursor: null }));
  result.current.fetchNextPage();

  await waitFor(() => expect(list).toHaveBeenCalledWith("c1", { cursor: "older-1" }));
});

it("can walk forward towards the newest, which is the whole point of prev_cursor", async () => {
  list.mockResolvedValue(page({ prev_cursor: "newer-1", next_cursor: "older-1" }));
  const { result } = await open("c1", "msg-7");
  await waitFor(() => expect(result.current.hasPreviousPage).toBe(true));

  list.mockResolvedValue(page({ prev_cursor: null, next_cursor: null }));
  result.current.fetchPreviousPage();

  await waitFor(() => expect(list).toHaveBeenCalledWith("c1", { after: "newer-1" }));
});

it("still knows there is older history after reading forward", async () => {
  list.mockResolvedValue(page({ prev_cursor: "newer-1", next_cursor: "older-1" }));
  const { result } = await open("c1", "msg-7");
  await waitFor(() => expect(result.current.hasPreviousPage).toBe(true));

  list.mockResolvedValue(page({ prev_cursor: null, next_cursor: null }));
  result.current.fetchPreviousPage();
  await waitFor(() => expect(result.current.hasPreviousPage).toBe(false));

  expect(result.current.hasNextPage).toBe(true);
});

describe("leaving a window for the live conversation", () => {
  const msg = (id: string) => ({ id, chat_id: "c1", original_text: id }) as never;

  async function openThen(chatId: string) {
    return renderHook(({ around }: { around?: string }) => useMessages(chatId, around), {
      initialProps: { around: "msg-7" as string | undefined },
      wrapper: ({ children }: { children: React.ReactNode }) => (
        <QueryClientProvider client={client}>{children}</QueryClientProvider>
      ),
    });
  }

  it("keeps the window on screen while the live tail loads, instead of blinking empty", async () => {
    list.mockResolvedValue(page({ messages: [msg("in-window")] }));
    const { result, rerender } = await openThen("c1");
    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    let resolveLive: (p: MessagePage) => void = () => {};
    list.mockImplementation(() => new Promise<MessagePage>((r) => (resolveLive = r)));
    await rerender({ around: undefined });

    expect(result.current.isLoading).toBe(false);
    expect(result.current.data?.pages[0].messages[0].id).toBe("in-window");

    resolveLive(page({ messages: [msg("newest")] }));
    await waitFor(() => expect(result.current.data?.pages[0].messages[0].id).toBe("newest"));
  });

  it("never stands in for another chat — that would show the wrong conversation", async () => {
    list.mockResolvedValue(page({ messages: [msg("in-c1")] }));
    const { result, rerender } = await renderHook(({ chatId }: { chatId: string }) => useMessages(chatId), {
      initialProps: { chatId: "c1" },
      wrapper: ({ children }: { children: React.ReactNode }) => (
        <QueryClientProvider client={client}>{children}</QueryClientProvider>
      ),
    });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    let resolveC2: (p: MessagePage) => void = () => {};
    list.mockImplementation(() => new Promise<MessagePage>((r) => (resolveC2 = r)));
    await rerender({ chatId: "c2" });

    expect(result.current.data).toBeUndefined();
    resolveC2(page());
  });
});

it("offers no forward paging in the live conversation — it is already at the newest", async () => {
  list.mockResolvedValue(page({ next_cursor: "older-1" }));

  const { result } = await open("c1");

  await waitFor(() => expect(result.current.isSuccess).toBe(true));
  expect(result.current.hasPreviousPage).toBe(false);
});
