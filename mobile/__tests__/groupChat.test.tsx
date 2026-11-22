import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, within } from "@testing-library/react-native";
import React from "react";
import { StyleSheet } from "react-native";

import { lightColors } from "@/constants/theme";

import { chatTitle } from "@/hooks/useChats";
import type { Message } from "@/types/chat";
import type { UserSummary } from "@/types/user";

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

const MINE: Message = { ...THEIRS, id: "m2", sender_id: "me", source_lang: "uk" };

const LEFTOVER: Message = { ...THEIRS, id: "m3", sender_id: "gone" };

let mockMessages: Message[] = [THEIRS];
let mockTyping: string[] = [];
let mockChatStyle = "auto";
let mockSenders: UserSummary[] = [];
let mockChatType = "group";
let mockTitle: string | null = "Реліз";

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
  useChats: () => ({
    data: [
      {
        id: "c1",
        type: mockChatType,
        title: mockTitle,
        style_preference: mockChatStyle,
        others_read_at: null,
        participants: [
          { id: "me", display_name: "Me", reading_language: "uk" },
          { id: "partner", display_name: "Pierre", reading_language: "fr" },
          { id: "third", display_name: "Marek", reading_language: "pl" },
        ],
      },
    ],
  }),
  useMarkRead: () => ({ mutate: jest.fn() }),
  useSetChatStyle: () => ({ mutate: jest.fn() }),
}));

jest.mock("@/hooks/useMessages", () => ({
  useMessages: () => ({
    data: { pages: [{ messages: mockMessages, events: [], senders: mockSenders }] },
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
  useWhoIsTyping: () => mockTyping,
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
  mockMessages = [THEIRS];
  mockTyping = [];
  mockChatStyle = "auto";
  mockSenders = [];
  mockChatType = "group";
  mockTitle = "Реліз";
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
});

afterEach(() => client.clear());

const open = async () =>
  render(
    <QueryClientProvider client={client}>
      <ChatScreen />
    </QueryClientProvider>,
  );

describe("a group conversation", () => {
  it("puts a name on somebody else's message — three people means you cannot tell otherwise", async () => {
    const view = await open();

    expect(view.getByTestId("bubble-sender")).toBeTruthy();
    expect(view.queryByText("Pierre")).not.toBeNull();
  });

  it("keeps the name clear of the rounded corner when the message is a photo", async () => {
    mockMessages = [
      {
        ...THEIRS,
        original_text: "",
        translated_text: null,
        attachment: {
          id: "att-1",
          kind: "image",
          file_name: "IMG_0042.jpg",
          content_type: "image/jpeg",
          size_bytes: 812_000,
          width: 1600,
          height: 1200,
        },
      },
    ];
    const view = await open();

    const name = StyleSheet.flatten(view.getByTestId("bubble-sender").props.style);
    expect(name.paddingHorizontal).toBeGreaterThanOrEqual(8);
    expect(name.paddingTop).toBeGreaterThan(0);
  });

  it("does not label your own message with your own name", async () => {
    mockMessages = [MINE];
    const view = await open();

    expect(view.queryByTestId("bubble-sender")).toBeNull();
  });

  it("leaves a two-person chat unlabelled", async () => {
    mockChatType = "direct";
    mockTitle = null;
    const view = await open();

    expect(view.queryByTestId("bubble-sender")).toBeNull();
  });

  it("keeps the name on a message whose author has left the group", async () => {
    mockMessages = [LEFTOVER];
    mockSenders = [{ id: "gone", display_name: "Тарас", reading_language: "uk", avatar_url: null }];

    const view = await open();

    expect(view.getByTestId("bubble-sender")).toHaveTextContent("Тарас");
  });

  it("prefers the current member list, so a rename shows through", async () => {
    mockSenders = [
      { id: "partner", display_name: "Стара назва", reading_language: "fr", avatar_url: null },
    ];

    const view = await open();

    expect(view.getByTestId("bubble-sender")).toHaveTextContent("Pierre");
  });

  it("shows how many people are in it instead of an online dot", async () => {
    const view = await open();

    expect(view.getByTestId("member-count")).toBeTruthy();
    expect(view.queryByTestId("presence-online")).toBeNull();
    expect(view.queryByTestId("presence-offline")).toBeNull();
  });

  it("still shows the dot in a two-person chat", async () => {
    mockChatType = "direct";
    mockTitle = null;
    const view = await open();

    expect(view.queryByTestId("presence-offline")).not.toBeNull();
    expect(view.queryByTestId("member-count")).toBeNull();
  });
});

describe("what a group is called", () => {
  const t = (key: "chat_fallback_title" | "deleted_user") => key;
  const group = (title: string | null) => ({
    title,
    type: "group",
    participants: [
      { id: "me", display_name: "Me" },
      { id: "partner", display_name: "Pierre" },
    ],
  });

  it("uses its own name", () => {
    expect(chatTitle(group("Реліз"), "me", t)).toBe("Реліз");
  });

  it("never borrows a member's name when it has none", () => {
    expect(chatTitle(group(null), "me", t)).toBe("chat_fallback_title");
  });

  it("still names a two-person chat after the other person", () => {
    const direct = { ...group(null), type: "direct" };

    expect(chatTitle(direct, "me", t)).toBe("Pierre");
  });
});

describe("who is typing", () => {
  it("names the one person typing in a group", async () => {
    mockTyping = ["partner"];
    const view = await open();

    expect(view.getByTestId("header-typing")).toHaveTextContent("Pierre друкує…");
  });

  it("names everyone typing at once", async () => {
    mockTyping = ["partner", "third"];
    const view = await open();

    expect(view.getByTestId("header-typing")).toHaveTextContent("Pierre, Marek друкують…");
  });

  it("needs no name in a two-person chat", async () => {
    mockChatType = "direct";
    mockTitle = null;
    mockTyping = ["partner"];
    const view = await open();

    expect(view.getByTestId("header-typing")).toHaveTextContent(/^друкує…$/);
  });

  it("shows hopping dots under the newest message while someone types", async () => {
    mockTyping = ["partner"];
    const view = await open();

    expect(view.getByTestId("typing-bubble")).toBeTruthy();
  });

  it("shows no dots when nobody is typing", async () => {
    mockTyping = [];
    const view = await open();

    expect(view.queryByTestId("typing-bubble")).toBeNull();
  });
});

describe("the style chip above the composer", () => {
  it("shows the chat's style icon in the chip, uncoloured", async () => {
    mockChatStyle = "gentle";
    const view = await open();

    const button = view.getByTestId("style-chip");
    expect(within(button).getByTestId("style-icon-gentle").props.color).toBe(
      lightColors.textSecondary,
    );
    expect(button.props.accessibilityLabel).toContain("Ніжний");
  });

  it("names the style in the chip's own words", async () => {
    mockChatStyle = "gentle";
    const view = await open();

    expect(within(view.getByTestId("style-chip")).getByText("Стиль: Ніжний")).toBeTruthy();
  });
});
