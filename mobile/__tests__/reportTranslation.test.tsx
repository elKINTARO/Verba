import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, waitFor } from "@testing-library/react-native";
import React from "react";

import type { Message } from "@/types/chat";

const mockTheirs: Message = {
  id: "m-theirs",
  chat_id: "c1",
  sender_id: "partner",
  source_lang: "en",
  original_text: "Send it to 5 Downing Street",
  style: "business",
  reply_to_id: null,
  created_at: "2026-08-03T10:00:00Z",
  translated_text: "Надішли на Даунінг-стріт, 5",
  deleted_at: null,
};

const mockMine: Message = {
  ...mockTheirs,
  id: "m-mine",
  sender_id: "me",
  source_lang: "uk",
  original_text: "Дякую",
  translated_text: "Thank you",
};

const mockUntranslated: Message = {
  ...mockTheirs,
  id: "m-raw",
  original_text: "No translation yet",
  translated_text: null,
};

const mockReport = jest.fn(async (_messageId: string, _comment: string | null) => null);

jest.mock("@/services/messages", () => ({
  messagesService: {
    reportTranslation: (messageId: string, comment: string | null) =>
      mockReport(messageId, comment),
  },
}));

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
  useSession: () => ({
    data: {
      id: "me",
      display_name: "Me",
      reading_language: "uk",
      realtime_translation_enabled: true,
    },
  }),
}));

jest.mock("@/hooks/useChats", () => ({
  chatTitle: () => "Partner",
  useChats: () => ({
    data: [
      {
        id: "c1",
        style_preference: "auto",
        realtime_translation_enabled: true,
        participants: [
          { id: "me", display_name: "Me", reading_language: "uk" },
          { id: "partner", display_name: "Partner", reading_language: "en" },
        ],
      },
    ],
  }),
  useMarkRead: () => ({ mutate: jest.fn() }),
  useSetChatStyle: () => ({ mutate: jest.fn() }),
}));

jest.mock("@/hooks/useMessages", () => {
  const actual = jest.requireActual("@/hooks/useMessages");
  return {
    ...actual,
    useMessages: () => ({
      data: { pages: [{ messages: [mockUntranslated, mockTheirs, mockMine], events: [] }] },
      isLoading: false,
      fetchNextPage: jest.fn(),
      hasNextPage: false,
      isFetchingNextPage: false,
    }),
    useDeleteMessage: () => ({ mutate: jest.fn() }),
    useEditMessage: () => ({ mutate: jest.fn() }),
    useRequestTranslation: () => ({ mutate: jest.fn() }),
  };
});

jest.mock("@/hooks/useContacts", () => ({ useAliases: () => new Map() }));
jest.mock("@/hooks/usePresence", () => ({ useIsOnline: () => false }));
jest.mock("@/hooks/useTyping", () => ({
  useWhoIsTyping: () => [],
  useSendTyping: () => jest.fn(),
}));
jest.mock("@/services/notifications", () => ({ openChat: jest.fn(), closeChat: jest.fn() }));
jest.mock("@/services/ws", () => ({
  chatSocket: {
    send: jest.fn(() => true),
    subscribe: jest.fn(() => jest.fn()),
    onReconnect: jest.fn(() => jest.fn()),
  },
}));

import ChatScreen from "@/app/chat/[chatId]";

beforeEach(() => {
  mockReport.mockClear();
  mockReport.mockResolvedValue(null);
});

function renderChat() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <ChatScreen />
    </QueryClientProvider>,
  );
}

async function openMenu(view: Awaited<ReturnType<typeof renderChat>>, body: string) {
  await fireEvent(view.getByText(body).parent!, "longPress");
}

it("offers the report on a translation somebody else's message was shown in", async () => {
  const view = await renderChat();

  await openMenu(view, mockTheirs.translated_text!);

  expect(view.queryByText("Поганий переклад")).not.toBeNull();
});

it("does not offer to report my own message, which nobody translated for me", async () => {
  const view = await renderChat();

  await openMenu(view, mockMine.original_text);

  expect(view.queryByText("Поганий переклад")).toBeNull();
});

it("does not offer to report a message that has no translation yet", async () => {
  const view = await renderChat();

  await openMenu(view, mockUntranslated.original_text);

  expect(view.queryByText("Поганий переклад")).toBeNull();
});

it("sends the comment for that message and thanks the reader", async () => {
  const view = await renderChat();
  await openMenu(view, mockTheirs.translated_text!);
  await fireEvent.press(view.getByText("Поганий переклад"));

  await fireEvent.changeText(view.getByTestId("report-comment"), "Адреса перекладена навпаки");
  fireEvent.press(view.getByTestId("report-send"));

  await waitFor(() =>
    expect(mockReport).toHaveBeenCalledWith("m-theirs", "Адреса перекладена навпаки"),
  );
  await waitFor(() => expect(view.queryByText("Дякуємо, передали")).not.toBeNull());
  view.unmount();
});

it("sends nothing in place of a comment nobody wrote", async () => {
  const view = await renderChat();
  await openMenu(view, mockTheirs.translated_text!);
  await fireEvent.press(view.getByText("Поганий переклад"));

  await fireEvent.changeText(view.getByTestId("report-comment"), "   ");
  fireEvent.press(view.getByTestId("report-send"));

  await waitFor(() => expect(mockReport).toHaveBeenCalledWith("m-theirs", null));
  view.unmount();
});

it("keeps the sheet open and says so when the report does not reach us", async () => {
  mockReport.mockRejectedValue(new Error("offline"));
  const view = await renderChat();
  await openMenu(view, mockTheirs.translated_text!);
  await fireEvent.press(view.getByText("Поганий переклад"));

  fireEvent.press(view.getByTestId("report-send"));

  await waitFor(() => expect(view.queryByTestId("report-error")).not.toBeNull());
  expect(view.queryByText("Дякуємо, передали")).toBeNull();
});

it("caps the comment at what the server will accept", async () => {
  const view = await renderChat();
  await openMenu(view, mockTheirs.translated_text!);
  await fireEvent.press(view.getByText("Поганий переклад"));

  expect(view.getByTestId("report-comment").props.maxLength).toBe(500);
});
