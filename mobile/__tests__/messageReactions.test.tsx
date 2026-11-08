import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render } from "@testing-library/react-native";
import * as Haptics from "expo-haptics";
import React from "react";
import { StyleSheet } from "react-native";

import type { Message } from "@/types/chat";

const THUMB = "👍";
const HEART = "❤️";

let mockReactions: Message["reactions"];

const theirs = (): Message => ({
  id: "m-theirs",
  chat_id: "c1",
  sender_id: "partner",
  source_lang: "en",
  original_text: "Deal is closed",
  style: "auto",
  reply_to_id: null,
  created_at: "2026-08-04T10:00:00Z",
  translated_text: "Угоду закрито",
  deleted_at: null,
  reactions: mockReactions,
});

const gone = (): Message => ({
  ...theirs(),
  id: "m-gone",
  original_text: "",
  translated_text: null,
  deleted_at: "2026-08-04T11:00:00Z",
  reactions: [],
});

const mine = (): Message => ({
  ...theirs(),
  id: "m-mine",
  sender_id: "me",
  source_lang: "uk",
  original_text: "Дякую",
  translated_text: null,
  reactions: [],
});

jest.mock("@/services/clipboard", () => ({ copyText: () => true }));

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
  useMessages: () => ({
    data: { pages: [{ messages: [theirs(), mine(), gone()], events: [] }] },
    isLoading: false,
    fetchNextPage: jest.fn(),
    hasNextPage: false,
    isFetchingNextPage: false,
  }),
  useDeleteMessage: () => ({ mutate: jest.fn() }),
  useEditMessage: () => ({ mutate: jest.fn() }),
  canEdit: jest.requireActual("@/hooks/useMessages").canEdit,
  useRequestTranslation: () => ({ mutate: jest.fn() }),
  messagesKey: (chatId: string) => ["messages", chatId],
  updateMessagePages: jest.requireActual("@/hooks/useMessages").updateMessagePages,
}));

jest.mock("@/hooks/useContacts", () => ({ useAliases: () => new Map() }));
jest.mock("@/hooks/usePresence", () => ({ useIsOnline: () => false }));
jest.mock("@/hooks/useTyping", () => ({
  useWhoIsTyping: () => [],
  useSendTyping: () => jest.fn(),
}));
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

beforeEach(() => {
  mockReactions = [];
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

async function longPressTheirs(view: Awaited<ReturnType<typeof open>>) {
  await fireEvent(view.getByText("Угоду закрито").parent!, "longPress");
}

const reactionFrames = () =>
  mockSend.mock.calls
    .map(([frame]) => frame as { type: string; payload: Record<string, unknown> })
    .filter((f) => f.type === "reaction.set");

describe("the menu that opens on a long press", () => {
  it("offers the emoji bar", async () => {
    const view = await open();

    await longPressTheirs(view);

    expect(view.queryByTestId("reaction-bar")).not.toBeNull();
    expect(view.queryByTestId(`react-${THUMB}`)).not.toBeNull();
  });

  it("keeps reply and copy, now as icons rather than a list", async () => {
    const view = await open();

    await longPressTheirs(view);

    expect(view.queryByTestId("action-reply")).not.toBeNull();
    expect(view.queryByTestId("action-copy")).not.toBeNull();
  });

  it("offers delete only on my own message", async () => {
    const view = await open();

    await longPressTheirs(view);
    expect(view.queryByTestId("action-delete")).toBeNull();

    await fireEvent.press(view.getByTestId("actions-backdrop"));
    await fireEvent(view.getByText("Дякую").parent!, "longPress");

    expect(view.queryByTestId("action-delete")).not.toBeNull();
  });

  it("is anchored to the message, not parked at the bottom of the screen", async () => {
    const view = await open();

    await longPressTheirs(view);

    const top = (id: string) =>
      (StyleSheet.flatten(view.getByTestId(id).props.style as never) as { top: number }).top;
    expect(top("reaction-bar")).toBeGreaterThan(220);
    expect(top("reaction-bar")).toBeLessThan(300);
    expect(top("message-action-bar")).toBeGreaterThan(360);
    expect(top("message-action-bar")).toBeLessThan(420);
  });

  it("closes on a tap outside", async () => {
    const view = await open();
    await longPressTheirs(view);

    await fireEvent.press(view.getByTestId("actions-backdrop"));

    expect(view.queryByTestId("reaction-bar")).toBeNull();
  });

  it("does not open on a deleted message — there is nothing there to react to", async () => {
    const view = await open();

    await fireEvent(view.getByText("Повідомлення видалено").parent!, "longPress");

    expect(view.queryByTestId("reaction-bar")).toBeNull();
  });
});

describe("opening it without holding", () => {
  const tapTheirs = (view: Awaited<ReturnType<typeof open>>) =>
    fireEvent.press(view.getByText("Угоду закрито").parent!);

  const settle = () => act(() => new Promise((resolve) => setTimeout(resolve, 350)));

  it("opens on a plain tap — a hold you can get wrong is not the only way in", async () => {
    const view = await open();

    await tapTheirs(view);
    await settle();

    expect(view.queryByTestId("reaction-bar")).not.toBeNull();
  });

  it("holds the menu back long enough for a quick double tap to land", async () => {
    const view = await open();

    await tapTheirs(view);
    await act(() => new Promise((resolve) => setTimeout(resolve, 80)));

    expect(view.queryByTestId("reaction-bar")).toBeNull();
  });

  it("does not let the browser grab the second tap to select a word", async () => {
    const view = await open();

    const style = StyleSheet.flatten(
      view.getByText("Угоду закрито").parent!.props.style as never,
    ) as { userSelect?: string };

    expect(style.userSelect).toBe("none");
  });


  const tapBeside = (view: Awaited<ReturnType<typeof open>>, index = 0) =>
    fireEvent.press(view.getAllByTestId("message-row")[index]);

  it("opens on a tap in the empty space beside the message, not only on the bubble", async () => {
    const view = await open();

    await tapBeside(view);
    await settle();

    expect(view.queryByTestId("reaction-bar")).not.toBeNull();
  });

  it("reacts on a double tap in the empty space beside the message", async () => {
    const view = await open();

    await tapBeside(view);
    await tapBeside(view);

    expect(reactionFrames()[0].payload).toEqual({ message_id: "m-theirs", emoji: THUMB });
  });

  it("counts a tap on the bubble and one beside it as the same double tap", async () => {
    const view = await open();

    await tapTheirs(view);
    await tapBeside(view);
    await settle();

    expect(reactionFrames()[0].payload).toEqual({ message_id: "m-theirs", emoji: THUMB });
    expect(view.queryByTestId("reaction-bar")).toBeNull();
  });

  it("takes my reaction off on a double tap beside the message", async () => {
    mockReactions = [{ emoji: HEART, user_ids: ["me"] }];
    const view = await open();

    await tapBeside(view);
    await tapBeside(view);

    expect(reactionFrames()[0].payload).toEqual({ message_id: "m-theirs", emoji: null });
  });

  it("keeps the buttons inside the row reachable one by one for a screen reader", async () => {
    const view = await open();

    expect(view.getAllByTestId("message-row")[0].props.accessible).toBe(false);
  });

  it("still opens on a long press at once, with nothing to wait for", async () => {
    const view = await open();

    await longPressTheirs(view);

    expect(view.queryByTestId("reaction-bar")).not.toBeNull();
  });

  it("reacts on a double tap", async () => {
    const view = await open();

    await tapTheirs(view);
    await tapTheirs(view);

    expect(reactionFrames()[0].payload).toEqual({ message_id: "m-theirs", emoji: THUMB });
  });

  it("answers the hold with a bump the hand can feel", async () => {
    const bump = jest.spyOn(Haptics, "impactAsync");
    const view = await open();

    await longPressTheirs(view);

    expect(bump).toHaveBeenCalledTimes(1);
    bump.mockRestore();
  });

  it("marks a reaction landing with a lighter tick, and a plain tap with nothing", async () => {
    const tick = jest.spyOn(Haptics, "selectionAsync");
    const bump = jest.spyOn(Haptics, "impactAsync");
    const view = await open();

    await tapTheirs(view);
    await tapTheirs(view);

    expect(tick).toHaveBeenCalledTimes(1);
    expect(bump).not.toHaveBeenCalled();
    tick.mockRestore();
    bump.mockRestore();
  });

  it("cancels the pending menu rather than letting it arrive afterwards", async () => {
    const view = await open();

    await tapTheirs(view);
    await tapTheirs(view);
    await settle();

    expect(view.queryByTestId("reaction-bar")).toBeNull();
  });

  it("takes the quick reaction off when it is already mine", async () => {
    mockReactions = [{ emoji: THUMB, user_ids: ["me"] }];
    const view = await open();

    await tapTheirs(view);
    await tapTheirs(view);

    expect(reactionFrames()[0].payload).toEqual({ message_id: "m-theirs", emoji: null });
  });

  it("reacts on a slow second tap too, through the open menu", async () => {
    const view = await open();

    await tapTheirs(view);
    await settle();
    await fireEvent.press(view.getByTestId("quick-react"));

    expect(reactionFrames()[0].payload).toEqual({ message_id: "m-theirs", emoji: THUMB });
    expect(view.queryByTestId("reaction-bar")).toBeNull();
  });

  it("clears a different emoji of mine rather than swapping it for the quick one", async () => {
    mockReactions = [{ emoji: HEART, user_ids: ["me"] }];
    const view = await open();

    await tapTheirs(view);
    await tapTheirs(view);

    expect(reactionFrames()[0].payload).toEqual({ message_id: "m-theirs", emoji: null });
  });

  it("clears it through the menu too, on a slow double tap", async () => {
    mockReactions = [{ emoji: HEART, user_ids: ["me"] }];
    const view = await open();

    await tapTheirs(view);
    await settle();
    await fireEvent.press(view.getByTestId("quick-react"));

    expect(reactionFrames()[0].payload).toEqual({ message_id: "m-theirs", emoji: null });
  });

  it("leaves someone else's emoji alone and adds mine", async () => {
    mockReactions = [{ emoji: HEART, user_ids: ["partner"] }];
    const view = await open();

    await tapTheirs(view);
    await tapTheirs(view);

    expect(reactionFrames()[0].payload).toEqual({ message_id: "m-theirs", emoji: THUMB });
  });

  it("takes a slow one off again when it is already mine", async () => {
    mockReactions = [{ emoji: THUMB, user_ids: ["me"] }];
    const view = await open();

    await tapTheirs(view);
    await settle();
    await fireEvent.press(view.getByTestId("quick-react"));

    expect(reactionFrames()[0].payload).toEqual({ message_id: "m-theirs", emoji: null });
  });

  it("still dismisses on a tap away, which is the way out", async () => {
    const view = await open();

    await tapTheirs(view);
    await settle();
    await fireEvent.press(view.getByTestId("actions-backdrop"));

    expect(reactionFrames()).toHaveLength(0);
    expect(view.queryByTestId("reaction-bar")).toBeNull();
  });
});

describe("reacting", () => {
  it("sends the emoji I chose and closes the menu", async () => {
    const view = await open();
    await longPressTheirs(view);

    await fireEvent.press(view.getByTestId(`react-${THUMB}`));

    expect(reactionFrames()[0].payload).toEqual({ message_id: "m-theirs", emoji: THUMB });
    expect(view.queryByTestId("reaction-bar")).toBeNull();
  });

  it("takes my reaction off when I press the one I already chose", async () => {
    mockReactions = [{ emoji: THUMB, user_ids: ["me"] }];
    const view = await open();
    await longPressTheirs(view);

    await fireEvent.press(view.getByTestId(`react-${THUMB}`));

    expect(reactionFrames()[0].payload).toEqual({ message_id: "m-theirs", emoji: null });
  });

  it("replaces it when I press a different one", async () => {
    mockReactions = [{ emoji: THUMB, user_ids: ["me"] }];
    const view = await open();
    await longPressTheirs(view);

    await fireEvent.press(view.getByTestId(`react-${HEART}`));

    expect(reactionFrames()[0].payload).toEqual({ message_id: "m-theirs", emoji: HEART });
  });

  it("says so instead of pretending, when the socket is down", async () => {
    mockSend.mockReturnValue(false);
    const view = await open();
    await longPressTheirs(view);

    await fireEvent.press(view.getByTestId(`react-${THUMB}`));

    expect(view.queryByText("Немає зв'язку — повідомлення не надіслано")).not.toBeNull();
  });
});

describe("the chips under the bubble", () => {
  it("shows an emoji somebody left", async () => {
    mockReactions = [{ emoji: THUMB, user_ids: ["partner"] }];
    const view = await open();

    expect(view.queryByTestId(`reaction-chip-${THUMB}`)).not.toBeNull();
  });

  it("hides the count when only one person reacted", async () => {
    mockReactions = [{ emoji: THUMB, user_ids: ["partner"] }];
    const view = await open();

    expect(view.queryByText("1")).toBeNull();
  });

  it("shows the count once more than one person agrees", async () => {
    mockReactions = [{ emoji: THUMB, user_ids: ["partner", "me"] }];
    const view = await open();

    expect(view.queryByText("2")).not.toBeNull();
  });

  it("shows nothing at all on a message nobody reacted to", async () => {
    const view = await open();

    expect(view.queryByTestId("reaction-chips")).toBeNull();
  });

  it("names who reacted when the chip is tapped", async () => {
    mockReactions = [{ emoji: THUMB, user_ids: ["partner"] }];
    const view = await open();

    await fireEvent.press(view.getByTestId(`reaction-chip-${THUMB}`));

    expect(view.queryByText("Pierre")).not.toBeNull();
  });

  it("offers a way out of my own reaction from there", async () => {
    mockReactions = [{ emoji: THUMB, user_ids: ["me"] }];
    const view = await open();
    await fireEvent.press(view.getByTestId(`reaction-chip-${THUMB}`));

    await fireEvent.press(view.getByText("Прибрати мою реакцію"));

    expect(reactionFrames()[0].payload).toEqual({ message_id: "m-theirs", emoji: null });
  });

  it("offers no such row for a reaction that is not mine", async () => {
    mockReactions = [{ emoji: THUMB, user_ids: ["partner"] }];
    const view = await open();

    await fireEvent.press(view.getByTestId(`reaction-chip-${THUMB}`));

    expect(view.queryByText("Прибрати мою реакцію")).toBeNull();
  });
});
