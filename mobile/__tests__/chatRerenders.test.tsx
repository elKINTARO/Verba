import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, waitFor } from "@testing-library/react-native";
import React from "react";

import { messagesKey } from "@/hooks/useMessages";
import { PRESENCE_KEY } from "@/hooks/usePresence";
import { updateMessagePages } from "@/hooks/useMessages";
import type { Message } from "@/types/chat";

const CHAT = "c1";

const message = (id: string, text: string): Message => ({
  id,
  chat_id: CHAT,
  sender_id: "partner",
  source_lang: "en",
  original_text: text,
  style: "auto",
  reply_to_id: null,
  created_at: "2026-08-04T10:00:00Z",
  translated_text: null,
  translation_pending: false,
  deleted_at: null,
  reactions: [],
  attachment: null,
});

const painted: string[] = [];

jest.mock("@/components/MessageBubble", () => {
  const actual = jest.requireActual("@/components/MessageBubble");
  const React = require("react");
  return {
    ...actual,
    MessageBubble: (props: { text: string }) => {
      painted.push(props.text);
      return React.createElement(actual.MessageBubble, props);
    },
  };
});

const headerPaints: string[] = [];

jest.mock("@/components/ChatHeader", () => {
  const actual = jest.requireActual("@/components/ChatHeader");
  const React = require("react");
  return {
    ...actual,
    ChatHeader: (props: { title: string }) => {
      headerPaints.push(props.title);
      return React.createElement(actual.ChatHeader, props);
    },
  };
});

jest.mock("expo-router", () => ({
  Stack: { Screen: () => null },
  useIsFocused: () => true,
  useLocalSearchParams: () => ({ chatId: CHAT }),
  useRouter: () => ({ push: jest.fn(), back: jest.fn(), replace: jest.fn() }),
}));
jest.mock("react-native-safe-area-context", () => ({
  useSafeAreaInsets: () => ({ top: 0, bottom: 0, left: 0, right: 0 }),
}));
jest.mock("@/hooks/useAuth", () => {
  const session = {
    data: {
      id: "me",
      display_name: "Me",
      reading_language: "uk",
      realtime_translation_enabled: true,
    },
  };
  return { useSession: () => session, SESSION_KEY: ["session"] };
});
jest.mock("@/hooks/useChats", () => {
  const chats = [
    {
      id: "c1",
      type: "direct",
      participants: [{ id: "partner", display_name: "Partner" }],
      style_preference: "auto",
    },
  ];
  const listing = { data: chats, isFetching: false };
  const mutation = { mutate: jest.fn() };
  return {
    ...jest.requireActual("@/hooks/useChats"),
    chatTitle: () => "Partner",
    useChats: () => listing,
    useMarkRead: () => mutation,
    useSetChatStyle: () => mutation,
  };
});
jest.mock("@/hooks/useContacts", () => {
  const aliases = new Map();
  return { useAliases: () => aliases };
});
jest.mock("@/hooks/useTyping", () => {
  const typing = jest.fn();
  return { useWhoIsTyping: () => [], useSendTyping: () => typing };
});
jest.mock("@/services/notifications", () => ({ openChat: jest.fn(), closeChat: jest.fn() }));
jest.mock("@/services/messages", () => ({
  messagesService: {
    list: jest.fn(async () => ({
      messages: [require("@/__tests__/chatRerenders.fixtures").first, require("@/__tests__/chatRerenders.fixtures").second],
      events: [],
      next_cursor: null,
      prev_cursor: null,
    })),
  },
}));
jest.mock("@/services/ws", () => ({
  chatSocket: {
    send: jest.fn(() => true),
    subscribe: jest.fn(() => jest.fn()),
    onReconnect: jest.fn(() => jest.fn()),
  },
}));

import ChatScreen from "@/app/chat/[chatId]";

let client: QueryClient;

async function openChatScreen() {
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  client.setQueryData(PRESENCE_KEY, { partner: false });
  const view = await render(
    <QueryClientProvider client={client}>
      <ChatScreen />
    </QueryClientProvider>,
  );
  await waitFor(() => expect(view.getByText("перше")).toBeTruthy());
  expect(painted).toContain("перше");
  expect(headerPaints.length).toBeGreaterThan(0);
  painted.length = 0;
  headerPaints.length = 0;
  return view;
}

afterEach(() => client.clear());

async function settle() {
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 20));
  });
}

it("does not repaint the messages when somebody else in the company comes online", async () => {
  await openChatScreen();

  await act(async () => {
    client.setQueryData(PRESENCE_KEY, { "somebody-else": true });
  });
  await settle();

  expect(painted).toEqual([]);
  expect(headerPaints).toEqual([]);
});

it("repaints only the message whose reactions changed", async () => {
  await openChatScreen();

  await act(async () => {
    updateMessagePages(client, messagesKey(CHAT), (old) => ({
      ...old,
      pages: old.pages.map((page) => ({
        ...page,
        messages: page.messages.map((m) =>
          m.id === "m-2" ? { ...m, reactions: [{ emoji: "👍", user_ids: ["partner"] }] } : m,
        ),
      })),
    }));
  });
  await settle();

  expect(painted).toEqual(["друге"]);
});
