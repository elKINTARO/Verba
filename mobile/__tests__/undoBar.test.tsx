import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render } from "@testing-library/react-native";
import { BackHandler, StyleSheet } from "react-native";
import React from "react";

import { control } from "@/constants/theme";
import type { Chat } from "@/types/chat";

let mockPending: string[] = [];

jest.mock("expo-router", () => ({
  useRouter: () => ({ push: jest.fn(), replace: jest.fn() }),
}));

const mockChats = [
  {
    id: "c1",
    type: "direct",
    title: null,
    participants: [
      { id: "me", display_name: "Me", reading_language: "uk" },
      { id: "pierre", display_name: "Pierre", reading_language: "fr" },
    ],
    last_message: null,
    unread_count: 0,
    style_preference: "auto",
    pinned: false,
    archived: false,
    created_at: "2026-08-01T10:00:00Z",
  },
] as unknown as Chat[];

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
    useUndoableDeleteChat: () => ({
      pendingIds: mockPending,
      schedule: jest.fn(),
      undo: jest.fn(),
    }),
  };
});

jest.mock("@/hooks/useContacts", () => ({ useAliases: () => new Map() }));
jest.mock("@/services/search", () => ({ searchService: { messages: jest.fn() } }));

import ChatsScreen from "@/app/(app)/index";

let client: QueryClient;

beforeEach(() => {
  mockPending = [];
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
});

afterEach(() => client.clear());

async function open() {
  return render(
    <QueryClientProvider client={client}>
      <ChatsScreen />
    </QueryClientProvider>,
  );
}

const box = (node: { props: { style?: unknown } }) => StyleSheet.flatten(node.props.style) as
  Record<string, number>;

describe("the undo bar after deleting a chat", () => {
  it("floats at the bottom edge instead of taking a row's worth of space", async () => {
    mockPending = ["c1"];
    const view = await open();

    const bar = box(view.getByTestId("undo-bar"));

    expect(bar.position).toBe("absolute");
    expect(bar.bottom).toBeGreaterThan(0);
  });

  it("shows how long is left to change your mind", async () => {
    mockPending = ["c1"];
    const view = await open();

    expect(view.getByTestId("undo-countdown")).toBeTruthy();
  });

  it("counts the chats when several went at once", async () => {
    mockPending = ["c1", "c2", "c3"];
    const view = await open();

    expect(view.getByText("Видалено чатів: 3")).toBeTruthy();
  });

  it("keeps it simple for a single chat", async () => {
    mockPending = ["c1"];
    const view = await open();

    expect(view.getByText("Чат видалено")).toBeTruthy();
  });

  it("is not on screen at all when nothing is waiting to be deleted", async () => {
    const view = await open();

    expect(view.queryByTestId("undo-bar")).toBeNull();
    expect(view.queryByTestId("undo-countdown")).toBeNull();
  });
});

it("lets the last chat scroll clear of the undo bar", async () => {
  const view = await open();

  const list = StyleSheet.flatten(view.getByTestId("chat-list").props.contentContainerStyle) as
    Record<string, number>;

  expect(list.paddingBottom).toBeGreaterThanOrEqual(control.tall);
});

describe("Android's back button while chats are selected", () => {
  it("drops the selection instead of leaving the app", async () => {
    const handlers: (() => boolean)[] = [];
    const spy = jest.spyOn(BackHandler, "addEventListener").mockImplementation(((
      _event: string,
      handler: () => boolean,
    ) => {
      handlers.push(handler);
      return { remove: () => handlers.splice(handlers.indexOf(handler), 1) };
    }) as never);
    const view = await open();
    expect(handlers).toHaveLength(0);

    await fireEvent(view.getByText("Pierre"), "longPress");
    expect(view.getByTestId("row-selected-check")).toBeTruthy();
    expect(handlers).toHaveLength(1);

    let consumed = false;
    await act(async () => {
      consumed = handlers[0]();
    });

    expect(consumed).toBe(true);
    expect(view.queryByTestId("row-selected-check")).toBeNull();
    expect(handlers).toHaveLength(0);
    spy.mockRestore();
  });
});
