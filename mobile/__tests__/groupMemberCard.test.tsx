import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render } from "@testing-library/react-native";
import React from "react";

import type { Chat } from "@/types/chat";

const mockPush = jest.fn();

const GROUP = {
  id: "c1",
  type: "group",
  title: "Реліз",
  participants: [
    { id: "me", display_name: "Me", reading_language: "uk" },
    { id: "u2", display_name: "Pierre", reading_language: "fr" },
  ],
} as unknown as Chat;

jest.mock("expo-router", () => ({
  Stack: { Screen: () => null },
  useLocalSearchParams: () => ({ chatId: "c1" }),
  useRouter: () => ({ push: mockPush, back: jest.fn(), replace: jest.fn(), canGoBack: () => true }),
}));

jest.mock("react-native-safe-area-context", () => ({
  useSafeAreaInsets: () => ({ top: 0, bottom: 0, left: 0, right: 0 }),
}));

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: { id: "me", display_name: "Me", reading_language: "uk" } }),
}));

jest.mock("@/hooks/useChats", () => ({
  useChats: () => ({ data: [GROUP] }),
  useRenameGroup: () => ({ mutate: jest.fn(), isError: false }),
  useAddMembers: () => ({ mutate: jest.fn() }),
  useRemoveMember: () => ({ mutate: jest.fn() }),
  useLeaveGroup: () => ({ mutate: jest.fn() }),
  useSetChatTranslation: () => ({ mutate: jest.fn(), isError: false }),
}));

jest.mock("@/hooks/useContacts", () => ({
  useAliases: () => new Map(),
  useContacts: () => ({ data: [], isLoading: false }),
}));

import GroupScreen from "@/app/group/[chatId]";

let client: QueryClient;

beforeEach(() => {
  mockPush.mockClear();
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
});

afterEach(() => client.clear());

const open = async () =>
  render(
    <QueryClientProvider client={client}>
      <GroupScreen />
    </QueryClientProvider>,
  );

it("opens a member's card when I tap their name", async () => {
  const view = await open();

  await fireEvent.press(view.getByTestId("group-member-u2"));

  expect(mockPush).toHaveBeenCalledWith("/contact/u2");
});

it("does not open a card for me", async () => {
  const view = await open();

  await fireEvent.press(view.getByTestId("group-member-me"));

  expect(mockPush).not.toHaveBeenCalled();
});

it("keeps the remove button apart from the name, so one tap does one thing", async () => {
  const view = await open();

  await fireEvent.press(view.getByTestId("group-remove-u2"));

  expect(mockPush).not.toHaveBeenCalled();
});
