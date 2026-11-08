import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react-native";
import * as Notifications from "expo-notifications";
import React from "react";
import { AppState } from "react-native";

import { CHATS_KEY } from "@/hooks/useChats";
import { useUnreadBadge } from "@/hooks/useUnreadBadge";
import { openChat, closeChat } from "@/services/notifications";

jest.mock("@/hooks/useAuth", () => ({ useSession: () => ({ data: { id: "me" } }) }));

const badge = Notifications.setBadgeCountAsync as jest.Mock;
const presented = Notifications.getPresentedNotificationsAsync as jest.Mock;
const dismiss = Notifications.dismissNotificationAsync as jest.Mock;

let client: QueryClient;

beforeEach(() => {
  badge.mockClear();
  dismiss.mockClear();
  client = new QueryClient();
});

afterEach(() => client.clear());

async function mount() {
  return await renderHook(() => useUnreadBadge(), {
    wrapper: ({ children }: { children: React.ReactNode }) => (
      <QueryClientProvider client={client}>{children}</QueryClientProvider>
    ),
  });
}

describe("the number on the app icon", () => {
  it("adds up what is unread across every chat", async () => {
    client.setQueryData(CHATS_KEY, [{ unread_count: 2 }, { unread_count: 0 }, { unread_count: 3 }]);

    await mount();

    expect(badge).toHaveBeenLastCalledWith(5);
  });

  it("goes down as soon as a chat is read", async () => {
    client.setQueryData(CHATS_KEY, [{ unread_count: 2 }, { unread_count: 3 }]);
    await mount();

    client.setQueryData(CHATS_KEY, [{ unread_count: 0 }, { unread_count: 3 }]);

    await waitFor(() => expect(badge).toHaveBeenLastCalledWith(3));
  });

  it("puts its own number back when the app comes forward, over whatever a push left there", async () => {
    let foreground: ((state: string) => void) | undefined;
    const original = AppState.addEventListener;
    AppState.addEventListener = ((event: string, listener: (state: string) => void) => {
      foreground = listener;
      return original.call(AppState, event as never, listener);
    }) as typeof AppState.addEventListener;
    client.setQueryData(CHATS_KEY, [{ unread_count: 0 }]);
    await mount();
    expect(badge).toHaveBeenLastCalledWith(0);
    badge.mockClear();

    await act(async () => foreground?.("active"));

    expect(badge).toHaveBeenLastCalledWith(0);
    AppState.addEventListener = original;
  });

  it("is cleared when the account signs out, so the next person sees no stranger's count", async () => {
    client.setQueryData(CHATS_KEY, [{ unread_count: 4 }]);
    const hook = await mount();

    await hook.unmount();

    expect(badge).toHaveBeenLastCalledWith(0);
  });
});

it("clears a chat's notifications from the tray once that chat is opened, and only that chat's", async () => {
  presented.mockResolvedValueOnce([
    { request: { identifier: "n-1", content: { data: { chat_id: "chat-a" } } } },
    { request: { identifier: "n-2", content: { data: { chat_id: "chat-b" } } } },
    { request: { identifier: "n-3", content: { data: { chat_id: "chat-a" } } } },
  ]);

  openChat("chat-a");

  await waitFor(() => expect(dismiss).toHaveBeenCalledTimes(2));
  expect(dismiss.mock.calls.map(([id]) => id)).toEqual(["n-1", "n-3"]);
  closeChat("chat-a");
});
