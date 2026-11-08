import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render } from "@testing-library/react-native";
import React from "react";

import type { Chat } from "@/types/chat";

const mockRename = jest.fn();
let mockRenameFailed = false;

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
  useRouter: () => ({ push: jest.fn(), back: jest.fn(), replace: jest.fn(), canGoBack: () => true }),
}));

jest.mock("react-native-safe-area-context", () => ({
  useSafeAreaInsets: () => ({ top: 0, bottom: 0, left: 0, right: 0 }),
}));

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: { id: "me", display_name: "Me", reading_language: "uk" } }),
}));

jest.mock("@/hooks/useChats", () => ({
  useChats: () => ({ data: [GROUP] }),
  useRenameGroup: () => ({ mutate: mockRename, isError: mockRenameFailed }),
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
  mockRename.mockClear();
  mockRenameFailed = false;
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

async function rename(view: Awaited<ReturnType<typeof open>>, next: string) {
  await fireEvent.press(view.getByTestId("group-rename"));
  await fireEvent.changeText(view.getByTestId("group-rename-input"), next);
  await fireEvent.press(view.getByTestId("group-rename-save"));
}

describe("renaming a group", () => {
  it("sends a real name", async () => {
    const view = await open();

    await rename(view, "Реліз 2.0");

    expect(mockRename).toHaveBeenCalledWith("Реліз 2.0");
  });

  it("refuses a name made of invisible characters, instead of failing at the server", async () => {
    const view = await open();

    await rename(view, "​​");

    expect(mockRename).not.toHaveBeenCalled();
    expect(view.queryByTestId("group-rename-input")).not.toBeNull();
  });

  it("says so when the rename did not go through", async () => {
    mockRenameFailed = true;

    const view = await open();

    expect(view.getByTestId("group-rename-error")).toBeTruthy();
  });

  it("stays quiet when nothing failed", async () => {
    const view = await open();

    expect(view.queryByTestId("group-rename-error")).toBeNull();
  });
});
