import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, waitFor } from "@testing-library/react-native";
import React from "react";

import type { Message } from "@/types/chat";

const MINE: Message = {
  id: "m-mine",
  chat_id: "c1",
  sender_id: "me",
  source_lang: "uk",
  original_text: "дедлан у птяницю",
  style: "auto",
  reply_to_id: null,
  created_at: new Date().toISOString(),
  translated_text: null,
  deleted_at: null,
  edited_at: null,
};

const THEIRS: Message = {
  ...MINE,
  id: "m-theirs",
  sender_id: "partner",
  original_text: "Le contrat est signé",
  source_lang: "fr",
  translated_text: "Договір підписано",
};

let mockMessages: Message[] = [MINE];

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

const mockEdit = jest.fn();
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
  useEditMessage: () => ({ mutate: mockEdit }),
  useRequestTranslation: () => ({ mutate: jest.fn() }),
  canEdit: jest.requireActual("@/hooks/useMessages").canEdit,
}));

jest.mock("@/hooks/usePresence", () => ({ useIsOnline: () => false }));
jest.mock("@/hooks/useTyping", () => ({
  useWhoIsTyping: () => [],
  useSendTyping: () => mockTyping,
}));
const mockTyping = jest.fn();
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
  mockEdit.mockClear();
  mockTyping.mockClear();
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

async function openMenu(view: Awaited<ReturnType<typeof open>>, index = 0) {
  await fireEvent(view.getAllByTestId("message-bubble")[index], "longPress");
  return view;
}

describe("the way into editing", () => {
  it("is offered on your own recent message", async () => {
    const view = await openMenu(await open());

    expect(view.queryByText("Редагувати")).not.toBeNull();
  });

  it("is not offered on somebody else's", async () => {
    mockMessages = [THEIRS];
    const view = await openMenu(await open());

    expect(view.queryByText("Редагувати")).toBeNull();
  });

  it("is gone once the window has passed", async () => {
    mockMessages = [{ ...MINE, created_at: new Date(Date.now() - 16 * 60 * 1000).toISOString() }];
    const view = await openMenu(await open());

    expect(view.queryByText("Редагувати")).toBeNull();
  });

  it("is not offered on a deleted message", async () => {
    mockMessages = [{ ...MINE, deleted_at: new Date().toISOString(), original_text: "" }];
    const view = await open();

    expect(view.queryAllByTestId("message-bubble")).toHaveLength(0);
  });
});

describe("the editor itself", () => {
  const startEditing = async () => {
    const view = await openMenu(await open());
    await fireEvent.press(view.getByText("Редагувати"));
    return view;
  };

  it("loads the message into the composer instead of an empty box", async () => {
    const view = await startEditing();

    expect(view.getByPlaceholderText("Повідомлення").props.value).toBe("дедлан у птяницю");
  });

  it("says what is happening, so the box is not mistaken for a new message", async () => {
    const view = await startEditing();

    expect(view.queryByTestId("edit-bar")).not.toBeNull();
  });

  it("sends the rewritten text", async () => {
    const view = await startEditing();

    await fireEvent.changeText(
      view.getByPlaceholderText("Повідомлення"),
      "дедлайн у п'ятницю",
    );
    await fireEvent.press(view.getByTestId("send-button"));

    expect(mockEdit).toHaveBeenCalledWith(
      { messageId: "m-mine", text: "дедлайн у п'ятницю" },
      expect.anything(),
    );
  });

  it("treats an unchanged save as a cancel rather than a round trip", async () => {
    const view = await startEditing();

    await fireEvent.press(view.getByTestId("send-button"));

    expect(mockEdit).not.toHaveBeenCalled();
    await waitFor(() => expect(view.queryByTestId("edit-bar")).toBeNull());
  });

  it("cancelling puts the empty composer back", async () => {
    const view = await startEditing();

    await fireEvent.press(view.getByTestId("cancel-edit"));

    expect(view.queryByTestId("edit-bar")).toBeNull();
    expect(view.getByPlaceholderText("Повідомлення").props.value).toBe("");
  });

  it("does not tell the other side you are typing a new message", async () => {
    const view = await startEditing();

    await fireEvent.changeText(view.getByPlaceholderText("Повідомлення"), "щось інше");

    expect(mockTyping).not.toHaveBeenCalled();
  });

  it("closes the bar as soon as the edit is sent", async () => {
    const view = await startEditing();

    await fireEvent.changeText(view.getByPlaceholderText("Повідомлення"), "виправлено");
    await fireEvent.press(view.getByTestId("send-button"));

    await waitFor(() => expect(view.queryByTestId("edit-bar")).toBeNull());
  });
});

describe("the mark on an edited message", () => {
  it("is shown to everyone, not only the author", async () => {
    mockMessages = [{ ...THEIRS, edited_at: new Date().toISOString() }];
    const view = await open();

    expect(view.queryByTestId("edited-mark")).not.toBeNull();
  });

  it("stays off a message nobody touched", async () => {
    const view = await open();

    expect(view.queryByTestId("edited-mark")).toBeNull();
  });
});
