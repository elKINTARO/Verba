import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, waitFor } from "@testing-library/react-native";
import React from "react";

import type { Message } from "@/types/chat";

const THEIRS: Message = {
  id: "m1",
  chat_id: "c1",
  sender_id: "partner",
  source_lang: "fr",
  original_text: "Le contrat est signé",
  style: "auto",
  reply_to_id: null,
  created_at: "2026-08-07T10:00:00.000Z",
  translated_text: "Договір підписано",
  deleted_at: null,
  edited_at: null,
};

let mockChats: unknown[] = [];

const chatWith = (blockedByMe: boolean) => [
  {
    id: "c1",
    type: "direct",
    title: null,
    style_preference: "auto",
    others_read_at: null,
    blocked_by_me: blockedByMe,
    participants: [
      { id: "me", display_name: "Me", reading_language: "uk" },
      { id: "partner", display_name: "Pierre", reading_language: "fr" },
    ],
  },
];
let mockAliases = new Map<string, string>();
const mockUnblock = jest.fn();

jest.mock("expo-router", () => ({
  Stack: { Screen: () => null },
  useIsFocused: () => true,
  useLocalSearchParams: () => ({ chatId: "c1" }),
  useRouter: () => ({
    push: jest.fn(),
    back: jest.fn(),
    replace: jest.fn(),
    canGoBack: () => true,
  }),
}));

jest.mock("react-native-safe-area-context", () => ({
  useSafeAreaInsets: () => ({ top: 0, bottom: 0, left: 0, right: 0 }),
}));

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: { id: "me", display_name: "Me", reading_language: "uk" } }),
}));

jest.mock("@/hooks/useChats", () => ({
  ...jest.requireActual("@/hooks/useChats"),
  useChats: () => ({ data: mockChats }),
  useMarkRead: () => ({ mutate: jest.fn() }),
  useSetChatStyle: () => ({ mutate: jest.fn() }),
}));

jest.mock("@/hooks/useMessages", () => ({
  useMessages: () => ({
    data: { pages: [{ messages: [THEIRS], events: [], senders: [] }] },
    isLoading: false,
    fetchNextPage: jest.fn(),
    hasNextPage: false,
    isFetchingNextPage: false,
    fetchPreviousPage: jest.fn(),
    hasPreviousPage: false,
    isFetchingPreviousPage: false,
  }),
  useDeleteMessage: () => ({ mutate: jest.fn() }),
  useEditMessage: () => ({ mutate: jest.fn() }),
  useRequestTranslation: () => ({ mutate: jest.fn() }),
  canEdit: jest.requireActual("@/hooks/useMessages").canEdit,
}));

jest.mock("@/hooks/usePresence", () => ({ useIsOnline: () => false }));
jest.mock("@/hooks/useTyping", () => ({
  useWhoIsTyping: () => [],
  useSendTyping: () => jest.fn(),
}));
jest.mock("@/hooks/useContacts", () => ({
  useAliases: () => mockAliases,
}));
jest.mock("@/services/notifications", () => ({ openChat: jest.fn(), closeChat: jest.fn() }));
jest.mock("@/services/ws", () => ({
  chatSocket: {
    send: jest.fn(() => true),
    subscribe: jest.fn(() => jest.fn()),
    onReconnect: jest.fn(() => jest.fn()),
  },
}));
jest.mock("@/services/blocks", () => ({
  blocksService: {
    list: async () => [],
    block: jest.fn(),
    unblock: (id: string) => mockUnblock(id),
  },
}));

import ChatScreen from "@/app/chat/[chatId]";

let client: QueryClient;

beforeEach(() => {
  mockChats = chatWith(true);
  mockAliases = new Map();
  mockUnblock.mockReset().mockResolvedValue(null);
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
});

afterEach(() => {
  cleanup();
  client.clear();
});

const open = async () =>
  render(
    <QueryClientProvider client={client}>
      <ChatScreen />
    </QueryClientProvider>,
  );

it("puts a bar where the message field was, naming the person I blocked", async () => {
  const view = await open();

  expect(view.queryByTestId("blocked-bar")).not.toBeNull();
  expect(view.queryByText("Заблоковано: Pierre")).not.toBeNull();
  expect(view.queryByTestId("send-button")).toBeNull();
});

it("names them as I do, when I gave them a name of my own", async () => {
  mockAliases = new Map([["partner", "Бухгалтер"]]);
  const view = await open();

  expect(view.queryByText("Заблоковано: Бухгалтер")).not.toBeNull();
});

it("shows a name with a dollar sign as it is written", async () => {
  mockAliases = new Map([["partner", "A$&B"]]);
  const view = await open();

  expect(view.queryByText("Заблоковано: A$&B")).not.toBeNull();
});

it("unblocks from the bar", async () => {
  const view = await open();

  await fireEvent.press(view.getByTestId("blocked-bar-unblock"));

  await waitFor(() => expect(mockUnblock).toHaveBeenCalledWith("partner"));
});

it("keeps the message field for a person I have not blocked", async () => {
  mockChats = chatWith(false);
  const view = await open();

  expect(view.queryByTestId("send-button")).not.toBeNull();
  expect(view.queryByTestId("blocked-bar")).toBeNull();
});

it("still shows what was said before the block", async () => {
  const view = await open();

  expect(view.queryByText("Договір підписано")).not.toBeNull();
});
