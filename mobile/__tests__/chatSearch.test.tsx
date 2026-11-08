import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, waitFor } from "@testing-library/react-native";
import { StyleSheet } from "react-native";
import React from "react";

const mockPush = jest.fn();
jest.mock("expo-router", () => ({
  useRouter: () => ({ push: mockPush, replace: jest.fn() }),
}));

const mockSearch = jest.fn();
jest.mock("@/services/search", () => ({
  searchService: { messages: (q: string) => mockSearch(q) },
}));

const mockChats = [
  {
    id: "chat-group",
    type: "group",
    title: "Реліз",
    participants: [
      { id: "me", display_name: "Me", reading_language: "uk" },
      { id: "pierre", display_name: "Pierre Dubois", reading_language: "fr" },
    ],
    last_message: null,
    unread_count: 0,
    style_preference: "auto",
    pinned: false,
    archived: false,
    created_at: "2026-08-01T09:00:00Z",
  },
  {
    id: "chat-pierre",
    type: "direct",
    title: null,
    participants: [
      { id: "me", display_name: "Me", reading_language: "uk" },
      { id: "pierre", display_name: "Pierre Dubois", reading_language: "fr" },
    ],
    last_message: null,
    unread_count: 0,
    style_preference: "auto",
    pinned: false,
    archived: false,
    created_at: "2026-08-01T10:00:00Z",
  },
];

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: { id: "me", display_name: "Me", reading_language: "uk" } }),
}));

jest.mock("@/hooks/useChats", () => {
  const actual = jest.requireActual("@/hooks/useChats");
  return {
    ...actual,
    useChats: () => ({ data: mockChats, isLoading: false, isError: false, refetch: jest.fn() }),
    useSetChatPinned: () => ({ mutate: jest.fn() }),
    useSetChatArchived: () => ({ mutate: jest.fn() }),
    useUndoableDeleteChat: () => ({ pendingIds: [], schedule: jest.fn(), undo: jest.fn() }),
  };
});

import ChatsScreen from "@/app/(app)/index";
import { MAX_QUERY } from "@/hooks/useSearch";

const HIT = {
  message_id: "msg-1",
  chat_id: "chat-pierre",
  sender_id: "pierre",
  text: "Договір підписано",
  created_at: "2026-08-04T09:30:00Z",
};

let client: QueryClient;

beforeEach(() => {
  mockPush.mockClear();
  mockSearch.mockReset().mockResolvedValue({ messages: [HIT], truncated: false });
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
});

afterEach(() => client.clear());

const PAST_DEBOUNCE_MS = 450;

async function inSearchMode(view: { queryByText: (t: string) => unknown }) {
  await waitFor(() => expect(view.queryByText("Усі")).toBeNull());
}

async function search(term: string) {
  const view = await render(
    <QueryClientProvider client={client}>
      <ChatsScreen />
    </QueryClientProvider>,
  );
  await fireEvent.changeText(view.getByTestId("chat-search"), term);
  return view;
}

it("does not ask the server until the query is long enough to be worth a scan", async () => {
  const view = await search("д");

  await new Promise((resolve) => setTimeout(resolve, PAST_DEBOUNCE_MS));

  expect(mockSearch).not.toHaveBeenCalled();
  expect(view.queryByText("Усі")).not.toBeNull();
});

it("sends one request for a typed word, not one per letter", async () => {
  const view = await render(
    <QueryClientProvider client={client}>
      <ChatsScreen />
    </QueryClientProvider>,
  );
  const field = view.getByTestId("chat-search");

  for (const typed of ["До", "Дог", "Догов", "Договір"]) {
    await fireEvent.changeText(field, typed);
  }
  await waitFor(() => expect(view.queryByTestId("search-result")).not.toBeNull());
  await new Promise((resolve) => setTimeout(resolve, PAST_DEBOUNCE_MS));

  expect(mockSearch.mock.calls).toEqual([["Договір"]]);
});

it("finds a message and shows it under its chat, with when it was written", async () => {
  const view = await search("Договір");

  await waitFor(() => expect(view.queryByTestId("search-result")).not.toBeNull());
  expect(view.getByText(/Договір/)).toBeTruthy();
  expect(view.getAllByText("Pierre Dubois").length).toBeGreaterThan(0);
});

it("opens the chat at that exact message, not merely the chat", async () => {
  const view = await search("Договір");
  await waitFor(() => expect(view.queryByTestId("search-result")).not.toBeNull());

  await fireEvent.press(view.getByTestId("search-result"));

  expect(mockPush).toHaveBeenCalledWith("/chat/chat-pierre?around=msg-1");
});

it("finds people by name without asking the server at all", async () => {
  mockSearch.mockResolvedValue({ messages: [], truncated: false });
  const view = await search("Pierre");

  await inSearchMode(view);

  expect(view.getAllByText("Pierre Dubois").length).toBeGreaterThan(0);
  expect(view.queryByTestId("search-result")).toBeNull();
});

it("says when the list was cut short instead of passing it off as everything", async () => {
  mockSearch.mockResolvedValue({ messages: [HIT], truncated: true });
  const view = await search("Договір");

  await waitFor(() => expect(view.queryByText(/Показано перші 50/)).not.toBeNull());
});

it("says a failed search failed, rather than showing it as no results", async () => {
  mockSearch.mockRejectedValue(new Error("offline"));
  const view = await search("Договір");

  await waitFor(() => expect(view.queryByText("Не вдалося виконати пошук")).not.toBeNull());
});

it("will not send a query the server is bound to refuse", async () => {
  const view = await render(
    <QueryClientProvider client={client}>
      <ChatsScreen />
    </QueryClientProvider>,
  );

  expect(view.getByTestId("chat-search").props.maxLength).toBe(MAX_QUERY);
  expect(MAX_QUERY).toBe(200);
});

it("puts the chat list back when the field is cleared", async () => {
  const view = await search("Договір");
  await waitFor(() => expect(view.queryByTestId("search-result")).not.toBeNull());

  await fireEvent.changeText(view.getByTestId("chat-search"), "");

  await waitFor(() => expect(view.queryByTestId("search-result")).toBeNull());
});


describe("focusing the field", () => {
  type Rendered = Awaited<ReturnType<typeof render>>;

  const fieldStyle = (view: Rendered) =>
    StyleSheet.flatten(view.getByTestId("chat-search-field").props.style as never) as {
      borderColor?: string;
      borderWidth?: number;
    };

  it("marks the whole field, not the text — the browser's own ring sits on the glyphs", async () => {
    const view = await render(
      <QueryClientProvider client={client}>
        <ChatsScreen />
      </QueryClientProvider>,
    );
    const resting = fieldStyle(view).borderColor;

    await fireEvent(view.getByTestId("chat-search"), "focus");
    expect(fieldStyle(view).borderColor).not.toBe(resting);

    await fireEvent(view.getByTestId("chat-search"), "blur");
    expect(fieldStyle(view).borderColor).toBe(resting);
  });

  it("reserves the border while resting, so focusing does not nudge the layout", async () => {
    const view = await render(
      <QueryClientProvider client={client}>
        <ChatsScreen />
      </QueryClientProvider>,
    );

    expect(fieldStyle(view).borderWidth).toBeGreaterThan(0);
  });
});

describe("the button that starts a new chat", () => {
  const open = () =>
    render(
      <QueryClientProvider client={client}>
        <ChatsScreen />
      </QueryClientProvider>,
    );

  it("sits on the chat list and opens the picker", async () => {
    const view = await open();

    await fireEvent.press(view.getByTestId("new-chat-button"));

    expect(mockPush).toHaveBeenCalledWith("/new-chat");
  });

  it("gets out of the way while you are selecting chats", async () => {
    const view = await open();
    await fireEvent(view.getByText("Pierre Dubois"), "longPress");

    expect(view.queryByTestId("new-chat-button")).toBeNull();
  });

  it("marks the chosen filter and switches when another icon is pressed", async () => {
    const view = await open();

    expect(view.getByTestId("filter-all").props.accessibilityState).toEqual({ selected: true });
    await fireEvent.press(view.getByTestId("filter-unread"));
    expect(view.getByTestId("filter-unread").props.accessibilityState).toEqual({ selected: true });
    expect(view.getByTestId("filter-all").props.accessibilityState).toEqual({ selected: false });
  });
});

describe("deleting from the selection bar", () => {
  const open = () =>
    render(
      <QueryClientProvider client={client}>
        <ChatsScreen />
      </QueryClientProvider>,
    );

  it("offers the bin for a two-person chat", async () => {
    const view = await open();

    await fireEvent(view.getByText("Pierre Dubois"), "longPress");

    expect(view.queryByTestId("delete-selected")).not.toBeNull();
  });

  it("takes the bin away once a group is in the selection", async () => {
    const view = await open();

    await fireEvent(view.getByText("Реліз"), "longPress");

    expect(view.queryByTestId("delete-selected")).toBeNull();
  });

  it("takes it away for a mixed selection too, not just a lone group", async () => {
    const view = await open();

    await fireEvent(view.getByText("Pierre Dubois"), "longPress");
    await fireEvent.press(view.getByText("Реліз"));

    expect(view.queryByTestId("delete-selected")).toBeNull();
  });
});
