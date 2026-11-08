import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render } from "@testing-library/react-native";
import React from "react";

import type { Chat } from "@/types/chat";

const mockSetTranslation = jest.fn();
let mockTranslationOn = true;
let mockSetFailed = false;

const group = () =>
  ({
    id: "c1",
    type: "group",
    title: "Реліз",
    realtime_translation_enabled: mockTranslationOn,
    participants: [
      { id: "me", display_name: "Me", reading_language: "uk" },
      { id: "u2", display_name: "Pierre", reading_language: "fr" },
    ],
  }) as unknown as Chat;

jest.mock("expo-router", () => ({
  Stack: { Screen: () => null },
  useLocalSearchParams: () => ({ chatId: "c1" }),
  useRouter: () => ({ push: jest.fn(), back: jest.fn(), replace: jest.fn(), canGoBack: () => true }),
}));

jest.mock("react-native-safe-area-context", () => ({
  useSafeAreaInsets: () => ({ top: 0, bottom: 0, left: 0, right: 0 }),
}));

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: { id: "me", display_name: "Me", reading_language: "uk" } }),
}));

jest.mock("@/hooks/useChats", () => ({
  useChats: () => ({ data: [group()] }),
  useRenameGroup: () => ({ mutate: jest.fn(), isError: false }),
  useAddMembers: () => ({ mutate: jest.fn() }),
  useRemoveMember: () => ({ mutate: jest.fn() }),
  useLeaveGroup: () => ({ mutate: jest.fn() }),
  useSetChatTranslation: () => ({ mutate: mockSetTranslation, isError: mockSetFailed }),
}));

jest.mock("@/hooks/useContacts", () => ({
  useAliases: () => new Map(),
  useContacts: () => ({ data: [], isLoading: false }),
}));

import GroupScreen from "@/app/group/[chatId]";

let client: QueryClient;

beforeEach(() => {
  mockSetTranslation.mockClear();
  mockTranslationOn = true;
  mockSetFailed = false;
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
});

afterEach(() => client.clear());

async function open() {
  return render(
    <QueryClientProvider client={client}>
      <GroupScreen />
    </QueryClientProvider>,
  );
}

describe("turning translation off in one group", () => {
  it("shows the switch as the server has it, not as a fresh default", async () => {
    mockTranslationOn = false;

    const view = await open();

    expect(view.getByTestId("group-translation").props.accessibilityState).toEqual({ checked: false });
  });

  it("asks to turn it off", async () => {
    const view = await open();

    await fireEvent.press(view.getByTestId("group-translation"));

    expect(mockSetTranslation).toHaveBeenCalledWith(false);
  });

  it("asks to turn it back on", async () => {
    mockTranslationOn = false;

    const view = await open();

    await fireEvent.press(view.getByTestId("group-translation"));

    expect(mockSetTranslation).toHaveBeenCalledWith(true);
  });

  it("says so when the change did not reach the server", async () => {
    mockSetFailed = true;

    const view = await open();

    expect(view.getByTestId("group-translation-error")).toBeTruthy();
  });

  it("stays quiet when nothing failed", async () => {
    const view = await open();

    expect(view.queryByTestId("group-translation-error")).toBeNull();
  });
});
