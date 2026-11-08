import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, waitFor } from "@testing-library/react-native";
import React from "react";
import { Alert, FlatList } from "react-native";

import type { Message } from "@/types/chat";

const OLD: Message = {
  id: "msg-old",
  chat_id: "c1",
  sender_id: "partner",
  source_lang: "fr",
  original_text: "Le contrat est signé",
  style: "auto",
  reply_to_id: null,
  created_at: "2026-03-11T09:30:00Z",
  translated_text: "Договір підписано",
  deleted_at: null,
};

let mockAround: string | undefined;
const mockReplace = jest.fn();
const mockPush = jest.fn();
jest.mock("expo-router", () => ({
  Stack: { Screen: () => null },
  useIsFocused: () => true,
  useLocalSearchParams: () => ({ chatId: "c1", around: mockAround }),
  useRouter: () => ({ push: mockPush, back: jest.fn(), replace: mockReplace }),
}));

jest.mock("react-native-safe-area-context", () => ({
  useSafeAreaInsets: () => ({ top: 0, bottom: 0, left: 0, right: 0 }),
}));

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({
    data: { id: "me", display_name: "Me", reading_language: "uk" },
  }),
}));

const mockMarkRead = jest.fn();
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
  useMarkRead: () => ({ mutate: mockMarkRead }),
  useSetChatStyle: () => ({ mutate: jest.fn() }),
}));

jest.mock("@/hooks/useMessages", () => ({
  useMessages: () => ({
    data: { pages: [{ messages: [OLD], events: [] }] },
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
  canEdit: jest.requireActual("@/hooks/useMessages").canEdit,
  useRequestTranslation: () => ({ mutate: jest.fn() }),
}));

jest.mock("@/hooks/usePresence", () => ({ useIsOnline: () => false }));
jest.mock("@/hooks/useTyping", () => ({
  useWhoIsTyping: () => [],
  useSendTyping: () => jest.fn(),
}));
jest.mock("@/hooks/useContacts", () => ({ useAliases: () => new Map() }));
jest.mock("@/services/notifications", () => ({ openChat: jest.fn(), closeChat: jest.fn() }));

const mockSend = jest.fn((_frame: unknown) => true);
jest.mock("@/services/ws", () => ({
  chatSocket: {
    send: (frame: unknown) => mockSend(frame),
    subscribe: jest.fn(() => jest.fn()),
    onReconnect: jest.fn(() => jest.fn()),
  },
}));

import ChatScreen from "@/app/chat/[chatId]";

let client: QueryClient;

const scrollToOffset = jest
  .spyOn(FlatList.prototype, "scrollToOffset")
  .mockImplementation(() => {});

beforeEach(() => {
  scrollToOffset.mockClear();
  mockAround = undefined;
  mockMarkRead.mockClear();
  mockReplace.mockClear();
  mockPush.mockClear();
  mockSend.mockClear().mockReturnValue(true);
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

it("marks the chat read when it is opened normally", async () => {
  await open();

  await waitFor(() => expect(mockMarkRead).toHaveBeenCalledWith("c1"));
});

it("does not clear the badge when search dropped you into the past", async () => {
  mockAround = "msg-old";

  await open();

  expect(mockMarkRead).not.toHaveBeenCalled();
});

it("offers a way back to the live conversation from a window", async () => {
  mockAround = "msg-old";
  const view = await open();

  await fireEvent.press(view.getByTestId("jump-to-latest"));

  await waitFor(() => expect(mockReplace).toHaveBeenCalledWith("/chat/c1"));
});

it("scrolls out of a window before swapping it, so the two do not fight", async () => {
  mockAround = "msg-old";
  const view = await open();

  await fireEvent.press(view.getByTestId("jump-to-latest"));

  expect(scrollToOffset).toHaveBeenCalledWith({ offset: 0, animated: true });
  expect(mockReplace).not.toHaveBeenCalled();
});

it("then does swap, once the scroll has had its moment", async () => {
  jest.useFakeTimers();
  mockAround = "msg-old";
  const view = await open();

  await fireEvent.press(view.getByTestId("jump-to-latest"));
  jest.advanceTimersByTime(1000);

  expect(mockReplace).toHaveBeenCalledWith("/chat/c1");
  jest.useRealTimers();
});

it("lets you leave in that same second, instead of dragging you back in", async () => {
  jest.useFakeTimers();
  mockAround = "msg-old";
  const view = await open();

  await fireEvent.press(view.getByTestId("jump-to-latest"));
  await view.unmount();
  jest.advanceTimersByTime(1000);

  expect(mockReplace).not.toHaveBeenCalled();
  jest.useRealTimers();
});

describe("the way back to the newest message in a live chat", () => {
  const scroll = (view: Awaited<ReturnType<typeof open>>, y: number) =>
    fireEvent.scroll(view.getByTestId("message-list"), {
      nativeEvent: { contentOffset: { y, x: 0 } },
    });

  it("stays out of the way while you are already at the newest message", async () => {
    const view = await open();

    expect(view.queryByTestId("jump-to-latest")).toBeNull();
  });

  it("appears once you have scrolled up into the history", async () => {
    const view = await open();

    await scroll(view, 900);

    expect(view.queryByTestId("jump-to-latest")).not.toBeNull();
  });

  it("goes away again when you come back down", async () => {
    const view = await open();
    await scroll(view, 900);

    await scroll(view, 0);

    expect(view.queryByTestId("jump-to-latest")).toBeNull();
  });

  it("scrolls there instead of reloading — the message is already in the list", async () => {
    const view = await open();
    await scroll(view, 900);

    await fireEvent.press(view.getByTestId("jump-to-latest"));

    expect(scrollToOffset).toHaveBeenCalledWith({ offset: 0, animated: true });
    expect(mockReplace).not.toHaveBeenCalled();
  });
});

it("returns to the live view after sending from a window, instead of eating the message", async () => {
  mockAround = "msg-old";
  const view = await open();

  await fireEvent.changeText(view.getByPlaceholderText("Повідомлення"), "Дякую");
  await fireEvent.press(view.getByTestId("send-button"));

  expect(mockSend).toHaveBeenCalled();
  expect(mockReplace).toHaveBeenCalledWith("/chat/c1");
});

it("stays put after sending in the live conversation", async () => {
  const view = await open();

  await fireEvent.changeText(view.getByPlaceholderText("Повідомлення"), "Дякую");
  await fireEvent.press(view.getByTestId("send-button"));

  expect(mockSend).toHaveBeenCalled();
  expect(mockReplace).not.toHaveBeenCalled();
});

it("brings my own message into view after sending, even from up in the history", async () => {
  const view = await open();
  await fireEvent.scroll(view.getByTestId("message-list"), {
    nativeEvent: { contentOffset: { y: 900, x: 0 } },
  });

  await fireEvent.changeText(view.getByPlaceholderText("Повідомлення"), "Дякую");
  await fireEvent.press(view.getByTestId("send-button"));

  await waitFor(() =>
    expect(scrollToOffset).toHaveBeenCalledWith({ offset: 0, animated: true }),
  );
});

it("does not scroll on its own when nothing was sent", async () => {
  const view = await open();

  await fireEvent.changeText(view.getByPlaceholderText("Повідомлення"), "Дякую");

  expect(scrollToOffset).not.toHaveBeenCalled();
});

describe("how much of the conversation the list keeps mounted", () => {
  const listProps = async () => (await open()).getByTestId("message-list").props;

  it("keeps a handful of screens, not the FlatList default of ten either way", async () => {
    const { windowSize } = await listProps();

    expect(windowSize).toBeLessThan(21);
    expect(windowSize).toBeGreaterThanOrEqual(5);
  });

  it("fills the first screen in one batch instead of painting a gap first", async () => {
    const { initialNumToRender } = await listProps();

    expect(initialNumToRender).toBeGreaterThanOrEqual(12);
  });

  it("holds the reader's place when a message arrives above what they are reading", async () => {
    const { maintainVisibleContentPosition } = await listProps();

    expect(maintainVisibleContentPosition).toMatchObject({ minIndexForVisible: 0 });
  });

  it("still follows a new message in while the reader sits at the newest one", async () => {
    const { maintainVisibleContentPosition } = await listProps();

    expect(maintainVisibleContentPosition.autoscrollToTopThreshold).toBeGreaterThan(0);
  });

  it("leaves clipping to the platform — forcing it blanks bubbles in an inverted list", () => {
    const source: string = require("fs").readFileSync(
      require("path").join(__dirname, "..", "app", "chat", "[chatId].tsx"),
      "utf8",
    );

    expect(source).not.toMatch(/^\s*removeClippedSubviews\b/m);
  });
});

it("opens the other person's profile from the header menu", async () => {
  const view = await open();

  await fireEvent.press(view.getByTestId("chat-header-person"));
  await fireEvent.press(view.getByText("Відкрити профіль"));

  expect(mockPush).toHaveBeenCalledWith("/contact/partner");
});

it("offers to block the other person from the header menu, and asks first", async () => {
  const alert = jest.spyOn(Alert, "alert").mockImplementation(() => {});
  const view = await open();

  await fireEvent.press(view.getByTestId("chat-header-person"));
  await fireEvent.press(view.getByText("Заблокувати"));

  expect(alert).toHaveBeenCalledTimes(1);
  expect(view.queryByText("Відкрити профіль")).toBeNull();
  alert.mockRestore();
});

describe("landing on a quote the list has not measured yet", () => {
  const failed = async () => {
    const view = await open();
    return view.getByTestId("message-list").props.onScrollToIndexFailed as (
      info: { index: number; averageItemLength: number },
    ) => void;
  };

  it("settles on the quote you tapped last, not the one before it", async () => {
    jest.useFakeTimers();
    const scrollToIndex = jest
      .spyOn(FlatList.prototype, "scrollToIndex")
      .mockImplementation(() => {});
    const onFailed = await failed();

    onFailed({ index: 40, averageItemLength: 60 });
    onFailed({ index: 3, averageItemLength: 60 });
    jest.advanceTimersByTime(500);

    expect(scrollToIndex).toHaveBeenCalledTimes(1);
    expect(scrollToIndex).toHaveBeenCalledWith(expect.objectContaining({ index: 3 }));
    scrollToIndex.mockRestore();
    jest.useRealTimers();
  });

  it("drops the retry when the chat is left before it settles", async () => {
    jest.useFakeTimers();
    const scrollToIndex = jest
      .spyOn(FlatList.prototype, "scrollToIndex")
      .mockImplementation(() => {});
    const view = await open();
    const onFailed = view.getByTestId("message-list").props.onScrollToIndexFailed;

    onFailed({ index: 40, averageItemLength: 60 });
    await view.unmount();
    jest.advanceTimersByTime(500);

    expect(scrollToIndex).not.toHaveBeenCalled();
    scrollToIndex.mockRestore();
    jest.useRealTimers();
  });
});
