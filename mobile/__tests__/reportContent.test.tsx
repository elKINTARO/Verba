import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, waitFor } from "@testing-library/react-native";
import React from "react";

import type { Message } from "@/types/chat";

const mockTheirs: Message = {
  id: "m-theirs",
  chat_id: "c1",
  sender_id: "partner",
  source_lang: "en",
  original_text: "You are nobody",
  style: "auto",
  reply_to_id: null,
  created_at: "2026-08-03T10:00:00Z",
  translated_text: null,
  deleted_at: null,
};

const mockMine: Message = {
  ...mockTheirs,
  id: "m-mine",
  sender_id: "me",
  source_lang: "uk",
  original_text: "Дякую",
};

let mockAliases = new Map<string, string>();
const mockReport = jest.fn();
const mockBlock = jest.fn();

jest.mock("@/services/contentReports", () => ({
  ...jest.requireActual("@/services/contentReports"),
  contentReportsService: {
    report: (...args: unknown[]) => mockReport(...args),
  },
}));

jest.mock("@/services/blocks", () => ({
  blocksService: {
    list: async () => [],
    block: (id: string) => mockBlock(id),
    unblock: jest.fn(),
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
    data: { id: "me", display_name: "Me", reading_language: "uk", realtime_translation_enabled: true },
  }),
}));

jest.mock("@/hooks/useChats", () => ({
  ...jest.requireActual("@/hooks/useChats"),
  useChats: () => ({
    data: [
      {
        id: "c1",
        type: "direct",
        style_preference: "auto",
        realtime_translation_enabled: true,
        participants: [
          { id: "me", display_name: "Me", reading_language: "uk" },
          { id: "partner", display_name: "Pierre", reading_language: "en" },
        ],
      },
    ],
  }),
  useMarkRead: () => ({ mutate: jest.fn() }),
  useSetChatStyle: () => ({ mutate: jest.fn() }),
}));

jest.mock("@/hooks/useMessages", () => ({
  ...jest.requireActual("@/hooks/useMessages"),
  useMessages: () => ({
    data: { pages: [{ messages: [mockTheirs, mockMine], events: [] }] },
    isLoading: false,
    fetchNextPage: jest.fn(),
    hasNextPage: false,
    isFetchingNextPage: false,
  }),
  useDeleteMessage: () => ({ mutate: jest.fn() }),
  useEditMessage: () => ({ mutate: jest.fn() }),
  useRequestTranslation: () => ({ mutate: jest.fn() }),
}));

jest.mock("@/hooks/useContacts", () => ({ useAliases: () => mockAliases }));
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

let client: QueryClient;

beforeEach(() => {
  mockAliases = new Map();
  mockReport.mockReset().mockResolvedValue(null);
  mockBlock.mockReset().mockResolvedValue(null);
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
});

afterEach(() => client.clear());

const renderChat = async () =>
  render(
    <QueryClientProvider client={client}>
      <ChatScreen />
    </QueryClientProvider>,
  );

type View = Awaited<ReturnType<typeof renderChat>>;

async function openSheet(view: View) {
  await fireEvent(view.getByText("You are nobody").parent!, "longPress");
  await fireEvent.press(view.getByText("Поскаржитися"));
}

it("offers the report on somebody else's message", async () => {
  const view = await renderChat();

  await fireEvent(view.getByText("You are nobody").parent!, "longPress");

  expect(view.queryByText("Поскаржитися")).not.toBeNull();
});

it("does not offer it on my own message", async () => {
  const view = await renderChat();

  await fireEvent(view.getByText("Дякую").parent!, "longPress");

  expect(view.queryByText("Поскаржитися")).toBeNull();
});

it("offers it on a message that has no translation, unlike the translation report", async () => {
  const view = await renderChat();

  await fireEvent(view.getByText("You are nobody").parent!, "longPress");

  expect(view.queryByText("Поганий переклад")).toBeNull();
  expect(view.queryByText("Поскаржитися")).not.toBeNull();
});

it("will not send until a reason is picked", async () => {
  const view = await renderChat();
  await openSheet(view);

  await fireEvent.press(view.getByTestId("report-content-send"));

  expect(mockReport).not.toHaveBeenCalled();
});

it("sends the chosen reason and the comment, for this message in this chat", async () => {
  const view = await renderChat();
  await openSheet(view);

  await fireEvent.press(view.getByTestId("reason-harassment"));
  await fireEvent.changeText(view.getByTestId("report-content-comment"), "  Пише щодня  ");
  await fireEvent.press(view.getByTestId("report-content-send"));

  await waitFor(() =>
    expect(mockReport).toHaveBeenCalledWith("c1", "m-theirs", "harassment", "Пише щодня"),
  );
});

it("sends no comment at all when it is blank", async () => {
  const view = await renderChat();
  await openSheet(view);

  await fireEvent.press(view.getByTestId("reason-spam"));
  await fireEvent.changeText(view.getByTestId("report-content-comment"), "   ");
  await fireEvent.press(view.getByTestId("report-content-send"));

  await waitFor(() => expect(mockReport).toHaveBeenCalledWith("c1", "m-theirs", "spam", null));
});

it("blocks the author too, because the switch starts on", async () => {
  const view = await renderChat();
  await openSheet(view);

  expect(view.getByTestId("report-content-block").props.accessibilityState).toEqual({ checked: true });
  await fireEvent.press(view.getByTestId("reason-hate"));
  await fireEvent.press(view.getByTestId("report-content-send"));

  await waitFor(() => expect(mockBlock).toHaveBeenCalledWith("partner"));
  expect(mockReport).toHaveBeenCalledTimes(1);
});

it("blocks nobody when I switch it off", async () => {
  const view = await renderChat();
  await openSheet(view);

  await fireEvent.press(view.getByTestId("report-content-block"));
  await fireEvent.press(view.getByTestId("reason-hate"));
  await fireEvent.press(view.getByTestId("report-content-send"));

  await waitFor(() => expect(mockReport).toHaveBeenCalled());
  expect(mockBlock).not.toHaveBeenCalled();
});

it("names the author in the switch, as I know them", async () => {
  mockAliases = new Map([["partner", "Бухгалтер"]]);
  const view = await renderChat();
  await openSheet(view);

  expect(view.queryByText("Також заблокувати: Бухгалтер")).not.toBeNull();
});

it("says thank you and closes once it is sent", async () => {
  const view = await renderChat();
  await openSheet(view);

  await fireEvent.press(view.getByTestId("reason-sexual"));
  await fireEvent.press(view.getByTestId("report-content-send"));

  await waitFor(() => expect(view.queryByText("Дякуємо, модератор перегляне")).not.toBeNull());
  expect(view.queryByTestId("report-content-send")).toBeNull();
});

it("keeps the sheet open and says so when the report does not go through", async () => {
  mockReport.mockRejectedValue(new Error("down"));
  const view = await renderChat();
  await openSheet(view);

  await fireEvent.press(view.getByTestId("reason-spam"));
  await fireEvent.press(view.getByTestId("report-content-send"));

  await waitFor(() => expect(view.queryByTestId("report-content-error")).not.toBeNull());
  expect(view.queryByTestId("report-content-send")).not.toBeNull();
  expect(mockBlock).not.toHaveBeenCalled();
});

it("starts empty each time, so the last report's reason is not sent by accident", async () => {
  const view = await renderChat();
  await openSheet(view);
  await fireEvent.press(view.getByTestId("reason-spam"));
  await fireEvent.press(view.getByText("Скасувати"));

  await openSheet(view);
  await fireEvent.press(view.getByTestId("report-content-send"));

  expect(mockReport).not.toHaveBeenCalled();
});

it("still says the report went through when only the block failed, and where to retry", async () => {
  mockBlock.mockRejectedValue(new Error("down"));
  const view = await renderChat();
  await openSheet(view);

  await fireEvent.press(view.getByTestId("reason-spam"));
  await fireEvent.press(view.getByTestId("report-content-send"));

  await waitFor(() =>
    expect(view.queryByText(/Скаргу надіслано, але заблокувати не вдалося/)).not.toBeNull(),
  );
  expect(view.queryByTestId("report-content-send")).toBeNull();
  expect(mockReport).toHaveBeenCalledTimes(1);
});

it("cannot be dismissed while the report is on its way", async () => {
  mockReport.mockReturnValue(new Promise(() => {}));
  const view = await renderChat();
  await openSheet(view);

  await fireEvent.press(view.getByTestId("reason-spam"));
  await fireEvent.press(view.getByTestId("report-content-send"));
  await waitFor(() => expect(view.getByTestId("report-content-send")).toBeDisabled());
  await fireEvent.press(view.getByText("Скасувати"));

  expect(view.queryByTestId("report-content-send")).not.toBeNull();
});
