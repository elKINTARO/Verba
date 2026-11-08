import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react-native";
import React from "react";

import type { Message } from "@/types/chat";

const SENT_AT = "2026-08-06T10:00:00.000Z";

const MINE: Message = {
  id: "m-mine",
  chat_id: "c1",
  sender_id: "me",
  source_lang: "uk",
  original_text: "Готово?",
  style: "auto",
  reply_to_id: null,
  created_at: SENT_AT,
  translated_text: null,
  deleted_at: null,
  edited_at: null,
};

const THEIRS: Message = { ...MINE, id: "m-theirs", sender_id: "partner" };

let mockMessages: Message[] = [MINE];
let mockOthersReadAt: string | null = null;

jest.mock("expo-router", () => ({
  Stack: { Screen: () => null },
  useIsFocused: () => true,
  useLocalSearchParams: () => ({ chatId: "c1" }),
  useRouter: () => ({ push: jest.fn(), back: jest.fn(), replace: jest.fn() }),
}));

jest.mock("react-native-safe-area-context", () => ({
  useSafeAreaInsets: () => ({ top: 0, bottom: 0, left: 0, right: 0 }),
}));

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: { id: "me", display_name: "Me", reading_language: "uk" } }),
}));

jest.mock("@/hooks/useChats", () => ({
  chatTitle: () => "Pierre",
  useChats: () => ({
    data: [
      {
        id: "c1",
        style_preference: "auto",
        others_read_at: mockOthersReadAt,
        participants: [
          { id: "me", display_name: "Me", reading_language: "uk" },
          { id: "partner", display_name: "Pierre", reading_language: "fr" },
        ],
      },
    ],
  }),
  useMarkRead: () => ({ mutate: jest.fn() }),
  useSetChatStyle: () => ({ mutate: jest.fn() }),
}));

jest.mock("@/hooks/useMessages", () => ({
  useMessages: () => ({
    data: { pages: [{ messages: mockMessages, events: [] }] },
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
jest.mock("@/hooks/useContacts", () => ({ useAliases: () => new Map() }));
jest.mock("@/services/notifications", () => ({ openChat: jest.fn(), closeChat: jest.fn() }));
jest.mock("@/services/ws", () => ({
  chatSocket: {
    send: jest.fn(() => true),
    subscribe: jest.fn(() => jest.fn()),
    onReconnect: jest.fn(() => jest.fn()),
  },
}));

import ChatScreen from "@/app/chat/[chatId]";

let client: QueryClient;

beforeEach(() => {
  mockMessages = [MINE];
  mockOthersReadAt = null;
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
});

afterEach(() => client.clear());

const open = async () =>
  render(
    <QueryClientProvider client={client}>
      <ChatScreen />
    </QueryClientProvider>,
  );

describe("what the tick claims", () => {
  it("says only 'sent' while nobody has opened the chat", async () => {
    const view = await open();

    expect(view.queryByTestId("tick-sent")).not.toBeNull();
    expect(view.queryByTestId("tick-read")).toBeNull();
  });

  it("says 'read' once the other side has read past it", async () => {
    mockOthersReadAt = "2026-08-06T10:05:00.000Z";
    const view = await open();

    expect(view.queryByTestId("tick-read")).not.toBeNull();
    expect(view.queryByTestId("tick-sent")).toBeNull();
  });

  it("does not claim a message sent after they last looked", async () => {
    mockOthersReadAt = "2026-08-06T09:55:00.000Z";
    const view = await open();

    expect(view.queryByTestId("tick-sent")).not.toBeNull();
    expect(view.queryByTestId("tick-read")).toBeNull();
  });

  it("counts a message sent at the very moment they read as read", async () => {
    mockOthersReadAt = SENT_AT;
    const view = await open();

    expect(view.queryByTestId("tick-read")).not.toBeNull();
  });

  it("splits a history that straddles the line", async () => {
    mockMessages = [
      { ...MINE, id: "after", created_at: "2026-08-06T10:10:00.000Z" },
      { ...MINE, id: "before", created_at: "2026-08-06T09:50:00.000Z" },
    ];
    mockOthersReadAt = SENT_AT;
    const view = await open();

    expect(view.queryAllByTestId("tick-read")).toHaveLength(1);
    expect(view.queryAllByTestId("tick-sent")).toHaveLength(1);
  });

  it("puts no tick on somebody else's message — it is not yours to track", async () => {
    mockMessages = [THEIRS];
    mockOthersReadAt = "2026-08-06T10:05:00.000Z";
    const view = await open();

    expect(view.queryByTestId("tick-read")).toBeNull();
    expect(view.queryByTestId("tick-sent")).toBeNull();
  });
});
