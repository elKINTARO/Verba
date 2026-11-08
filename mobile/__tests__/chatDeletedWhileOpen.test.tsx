import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, waitFor } from "@testing-library/react-native";
import React from "react";

import type { Chat } from "@/types/chat";

const MINE = {
  id: "c1",
  type: "direct",
  style_preference: "auto",
  participants: [
    { id: "me", display_name: "Me", reading_language: "uk" },
    { id: "partner", display_name: "Pierre", reading_language: "fr" },
  ],
} as unknown as Chat;

let mockChatList: { data: Chat[] | undefined; isFetching: boolean } = {
  data: [MINE],
  isFetching: false,
};

const mockBack = jest.fn();
let mockFocused = true;
const mockReplace = jest.fn();
jest.mock("expo-router", () => ({
  Stack: { Screen: () => null },
  useIsFocused: () => mockFocused,
  useLocalSearchParams: () => ({ chatId: "c1" }),
  useRouter: () => ({
    push: jest.fn(),
    back: mockBack,
    replace: mockReplace,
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
  chatTitle: () => "Pierre",
  useChats: () => mockChatList,
  useMarkRead: () => ({ mutate: jest.fn() }),
  useSetChatStyle: () => ({ mutate: jest.fn() }),
}));

jest.mock("@/hooks/useMessages", () => ({
  useMessages: () => ({
    data: { pages: [{ messages: [], events: [] }] },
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
  canEdit: () => false,
  useRequestTranslation: () => ({ mutate: jest.fn() }),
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
  mockBack.mockClear();
  mockReplace.mockClear();
  mockFocused = true;
  mockChatList = { data: [MINE], isFetching: false };
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
});

afterEach(() => client.clear());

async function open() {
  return render(
    <QueryClientProvider client={client}>
      <ChatScreen />
    </QueryClientProvider>,
  );
}

describe("the chat I am standing in gets deleted for both", () => {
  it("steps out to the list instead of leaving an empty screen open", async () => {
    const view = await open();
    expect(mockBack).not.toHaveBeenCalled();

    mockChatList = { data: [], isFetching: false };
    await view.rerender(
      <QueryClientProvider client={client}>
        <ChatScreen />
      </QueryClientProvider>,
    );

    await waitFor(() => expect(mockBack).toHaveBeenCalled());
  });

  it("also leaves when the page was reloaded straight onto a chat that is gone", async () => {
    mockChatList = { data: [], isFetching: false };

    await open();

    await waitFor(() => expect(mockBack).toHaveBeenCalled());
  });

  it("leaves the screen on top alone when the chat vanishes beneath it", async () => {
    const view = await open();
    mockFocused = false;
    mockChatList = { data: [], isFetching: false };

    await view.rerender(
      <QueryClientProvider client={client}>
        <ChatScreen />
      </QueryClientProvider>,
    );

    expect(mockBack).not.toHaveBeenCalled();
  });

  it("steps out once it is back on top", async () => {
    mockFocused = false;
    mockChatList = { data: [], isFetching: false };
    const view = await open();

    mockFocused = true;
    await view.rerender(
      <QueryClientProvider client={client}>
        <ChatScreen />
      </QueryClientProvider>,
    );

    await waitFor(() => expect(mockBack).toHaveBeenCalledTimes(1));
  });

  it("stays put while the chat list has not arrived yet", async () => {
    mockChatList = { data: undefined, isFetching: true };

    await open();

    expect(mockBack).not.toHaveBeenCalled();
    expect(mockReplace).not.toHaveBeenCalled();
  });

  it("stays put while a chat opened from Contacts is still being fetched", async () => {
    mockChatList = { data: [], isFetching: true };

    await open();

    expect(mockBack).not.toHaveBeenCalled();
    expect(mockReplace).not.toHaveBeenCalled();
  });
});
