import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, waitFor } from "@testing-library/react-native";
import React from "react";
import { Animated, StyleSheet } from "react-native";

import type { Message } from "@/types/chat";

const mockMine: Message = {
  id: "m-mine",
  chat_id: "c1",
  sender_id: "me",
  source_lang: "uk",
  original_text: "IBAN UA00 3333 0000 0000 0000 0000 001",
  style: "auto",
  reply_to_id: null,
  created_at: "2026-08-03T10:00:00Z",
  translated_text: "IBAN UA00 ... (as the partner reads it)",
  deleted_at: null,
};

const mockTheirs: Message = {
  ...mockMine,
  id: "m-theirs",
  sender_id: "partner",
  source_lang: "en",
  original_text: "Send it to 5 Downing Street",
  translated_text: "Надішли на Даунінг-стріт, 5",
};

const mockCopy = jest.fn((_text: string) => true);
jest.mock("@/services/clipboard", () => ({ copyText: (text: string) => mockCopy(text) }));

jest.mock("expo-router", () => ({
  Stack: { Screen: () => null },
  useIsFocused: () => true,
  useLocalSearchParams: () => ({ chatId: "c1" }),
  useRouter: () => ({ push: jest.fn(), back: jest.fn(), replace: jest.fn() }),
}));

jest.mock("react-native-safe-area-context", () => ({
  useSafeAreaInsets: () => ({ top: 0, bottom: 0, left: 0, right: 0 }),
}));

let mockPrefersOriginal = false;
let mockChatTranslationOn = true;

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({
    data: {
      id: "me",
      display_name: "Me",
      reading_language: "uk",
      realtime_translation_enabled: !mockPrefersOriginal,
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
        realtime_translation_enabled: mockChatTranslationOn,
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

jest.mock("@/hooks/useMessages", () => ({
  useMessages: () => ({
    data: { pages: [{ messages: [mockTheirs, mockMine], events: [] }] },
    isLoading: false,
    fetchNextPage: jest.fn(),
    hasNextPage: false,
    isFetchingNextPage: false,
  }),
  useDeleteMessage: () => ({ mutate: jest.fn() }),
  useEditMessage: () => ({ mutate: jest.fn() }),
  canEdit: jest.requireActual("@/hooks/useMessages").canEdit,
  useRequestTranslation: () => ({ mutate: jest.fn() }),
}));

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
  mockCopy.mockClear();
  mockCopy.mockReturnValue(true);
  mockPrefersOriginal = false;
  mockChatTranslationOn = true;
});

let client: QueryClient;

function renderChat() {
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <ChatScreen />
    </QueryClientProvider>,
  );
}

async function longPressAndTap(body: string, action: string) {
  const view = await renderChat();
  const bubble = view.getByText(body).parent!;
  await fireEvent(bubble, "longPress");
  await fireEvent.press(view.getByText(action));
  return view;
}

it("offers Copy in the message menu", async () => {
  const view = await renderChat();

  await fireEvent(view.getByText(mockTheirs.translated_text!).parent!, "longPress");

  expect(view.queryByText("Копіювати")).not.toBeNull();
});

it("copies the translation the reader is looking at, not the foreign original", async () => {
  await longPressAndTap(mockTheirs.translated_text!, "Копіювати");

  expect(mockCopy).toHaveBeenCalledWith(mockTheirs.translated_text);
});

it("copies the original when the reader has turned realtime translation off", async () => {
  mockPrefersOriginal = true;

  await longPressAndTap(mockTheirs.original_text, "Копіювати");

  expect(mockCopy).toHaveBeenCalledWith(mockTheirs.original_text);
});

it("copies the original when translation is off in this chat alone", async () => {
  mockChatTranslationOn = false;

  await longPressAndTap(mockTheirs.original_text, "Копіювати");

  expect(mockCopy).toHaveBeenCalledWith(mockTheirs.original_text);
});

it("copies my own words from my own message, never the partner's rendering", async () => {
  await longPressAndTap(mockMine.original_text, "Копіювати");

  expect(mockCopy).toHaveBeenCalledWith(mockMine.original_text);
});

it("confirms the copy, then clears the confirmation on its own", async () => {
  const view = await longPressAndTap(mockTheirs.translated_text!, "Копіювати");

  expect(view.queryByText("Скопійовано")).not.toBeNull();
  await waitFor(() => expect(view.queryByText("Скопійовано")).toBeNull(), { timeout: 4000 });
});

describe("the confirmation fades out rather than blinking off", () => {
  const flat = (style: unknown): Record<string, unknown> =>
    (StyleSheet.flatten(style as never) as Record<string, unknown> | undefined) ?? {};

  const fades = () =>
    (Animated.timing as unknown as jest.Mock).mock.calls.filter(
      ([, config]) => config.toValue === 0 && config.duration > 0,
    );

  it("drives the confirmation's opacity, instead of a plain unanimated label", async () => {
    const view = await longPressAndTap(mockTheirs.translated_text!, "Копіювати");

    expect(flat(view.getByText("Скопійовано").props.style)).toHaveProperty("opacity");
  });

  it("holds the text readable first, then fades — it does not start vanishing at once", async () => {
    const timing = jest.spyOn(Animated, "timing");

    await longPressAndTap(mockTheirs.translated_text!, "Копіювати");

    expect(fades()).toHaveLength(1);
    expect(fades()[0][1]).toMatchObject({ toValue: 0, delay: expect.any(Number) });
    expect(fades()[0][1].delay).toBeGreaterThan(0);
    timing.mockRestore();
  });

  it("restarts the fade on a second copy, so it cannot appear already half-faded", async () => {
    const timing = jest.spyOn(Animated, "timing");
    const view = await renderChat();

    for (let i = 0; i < 2; i++) {
      await fireEvent(view.getByText(mockTheirs.translated_text!).parent!, "longPress");
      await fireEvent.press(view.getByText("Копіювати"));
    }

    expect(fades()).toHaveLength(2);
    timing.mockRestore();
  });
});

it("floats over the conversation instead of pushing it up and dropping it back", async () => {
  const view = await longPressAndTap(mockTheirs.translated_text!, "Копіювати");

  const style = StyleSheet.flatten(
    view.getByText("Скопійовано").props.style as never,
  ) as unknown as { position?: string };
  expect(style.position).toBe("absolute");
});

it("says so when the clipboard is unavailable instead of claiming success", async () => {
  mockCopy.mockReturnValue(false);

  const view = await longPressAndTap(mockTheirs.translated_text!, "Копіювати");

  expect(view.queryByText("Скопійовано")).toBeNull();
  expect(view.queryByText("Не вдалося скопіювати")).not.toBeNull();
});
