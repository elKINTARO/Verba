import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, waitFor } from "@testing-library/react-native";
import React from "react";
import { Alert } from "react-native";

import { CHATS_KEY } from "@/hooks/useChats";

let mockUserId = "pierre";
jest.mock("expo-router", () => ({
  Stack: { Screen: () => null },
  useLocalSearchParams: () => ({ userId: mockUserId }),
  useRouter: () => ({ push: jest.fn(), back: jest.fn(), replace: jest.fn(), canGoBack: () => true }),
}));

jest.mock("react-native-safe-area-context", () => ({
  useSafeAreaInsets: () => ({ top: 0, bottom: 0, left: 0, right: 0 }),
}));

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: { id: "me", display_name: "Me", reading_language: "uk" } }),
}));

let mockContacts: unknown[] = [];
jest.mock("@/services/contacts", () => ({
  contactsService: {
    list: async () => ({ contacts: mockContacts }),
    findByPhone: jest.fn(),
    add: jest.fn(),
    rename: jest.fn(),
    remove: jest.fn(),
  },
}));

let mockBlocked: { id: string }[] = [];
let mockListPending = false;
const mockBlock = jest.fn();
const mockUnblock = jest.fn();
jest.mock("@/services/blocks", () => ({
  blocksService: {
    list: () => (mockListPending ? new Promise(() => {}) : Promise.resolve(mockBlocked)),
    block: (id: string) => mockBlock(id),
    unblock: (id: string) => mockUnblock(id),
  },
}));

jest.mock("@/hooks/useChats", () => ({
  ...jest.requireActual("@/hooks/useChats"),
  useChats: () => ({ data: [] }),
  useOpenDirectChat: () => ({ mutate: jest.fn(), isPending: false }),
  useDeleteChat: () => ({ mutate: jest.fn() }),
}));

import ContactScreen from "@/app/contact/[userId]";

const PIERRE = {
  id: "pierre",
  display_name: "Pierre Dubois",
  alias: null,
  phone: "+33612345678",
  reading_language: "fr",
  avatar_url: null,
  is_contact: true,
};

let client: QueryClient;
let alert: jest.SpyInstance;

beforeEach(() => {
  mockUserId = "pierre";
  mockContacts = [PIERRE];
  mockBlocked = [];
  mockListPending = false;
  mockBlock.mockReset().mockResolvedValue(null);
  mockUnblock.mockReset().mockResolvedValue(null);
  alert = jest.spyOn(Alert, "alert").mockImplementation(() => {});
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
});

afterEach(() => {
  alert.mockRestore();
  client.clear();
});

async function open(listLoaded = true) {
  const view = await render(
    <QueryClientProvider client={client}>
      <ContactScreen />
    </QueryClientProvider>,
  );
  await waitFor(() => expect(view.queryByTestId("contact-phone-value")).not.toBeNull());
  if (listLoaded) {
    await waitFor(() => {
      const row = view.queryByTestId("contact-block") ?? view.getByTestId("contact-unblock");
      expect(row).toBeEnabled();
    });
  }
  return view;
}

// The confirm dialog opens after the press settles, so wait for it rather than
// reading the last alert straight away: under a loaded test run it was not
// there yet, and the test failed now and then.
async function confirmBlock() {
  await waitFor(() => expect(alert).toHaveBeenCalled());
  const buttons = alert.mock.calls.at(-1)?.[2] as { text: string; onPress?: () => void }[];
  buttons.find((button) => button.text === "Заблокувати")?.onPress?.();
}

it("asks first, naming the person, before blocking anyone", async () => {
  const view = await open();

  await fireEvent.press(view.getByTestId("contact-block"));

  expect(alert.mock.calls.at(-1)?.[0]).toContain("Pierre Dubois");
  expect(mockBlock).not.toHaveBeenCalled();
});

it("blocks them once I say yes", async () => {
  const view = await open();

  await fireEvent.press(view.getByTestId("contact-block"));
  await confirmBlock();

  await waitFor(() => expect(mockBlock).toHaveBeenCalledWith("pierre"));
});

it("offers to unblock someone I blocked, and does it without asking again", async () => {
  mockBlocked = [{ id: "pierre" }];
  const view = await open();

  await waitFor(() => expect(view.queryByTestId("contact-unblock")).not.toBeNull());
  expect(view.queryByTestId("contact-block")).toBeNull();
  await fireEvent.press(view.getByTestId("contact-unblock"));

  await waitFor(() => expect(mockUnblock).toHaveBeenCalledWith("pierre"));
  expect(alert).not.toHaveBeenCalled();
});

it("refreshes the chat list after blocking, because the chat screen reads it", async () => {
  const view = await open();
  client.setQueryData(CHATS_KEY, []);

  await fireEvent.press(view.getByTestId("contact-block"));
  await confirmBlock();

  await waitFor(() => expect(client.getQueryState(CHATS_KEY)?.isInvalidated).toBe(true));
});

it("says so when blocking did not go through", async () => {
  mockBlock.mockRejectedValue(new Error("down"));
  const view = await open();

  await fireEvent.press(view.getByTestId("contact-block"));
  await confirmBlock();

  await waitFor(() => expect(view.queryByTestId("contact-block-error")).not.toBeNull());
});

it("does not offer to block until I know whether I already have", async () => {
  mockListPending = true;
  const view = await open(false);

  await fireEvent.press(view.getByTestId("contact-block"));

  expect(alert).not.toHaveBeenCalled();
});

it("does not take a second tap while the first is still going through", async () => {
  mockBlock.mockReturnValue(new Promise(() => {}));
  const view = await open();

  await fireEvent.press(view.getByTestId("contact-block"));
  await confirmBlock();
  await waitFor(() => expect(mockBlock).toHaveBeenCalledTimes(1));
  await fireEvent.press(view.getByTestId("contact-block"));

  expect(alert).toHaveBeenCalledTimes(1);
});

it("shows a name with a dollar sign as it is written, in the question", async () => {
  mockContacts = [{ ...PIERRE, alias: "A$&B" }];
  const view = await open();

  await fireEvent.press(view.getByTestId("contact-block"));

  expect(alert.mock.calls.at(-1)?.[0]).toContain("A$&B");
});

describe("someone met only in a group", () => {
  beforeEach(() => {
    mockUserId = "marek";
    mockContacts = [];
  });

  async function openStranger() {
    client.setQueryData(CHATS_KEY, [
      {
        id: "group-1",
        type: "group",
        title: "Реліз",
        participants: [
          { id: "me", display_name: "Me", reading_language: "uk", avatar_url: null },
          { id: "marek", display_name: "Marek", reading_language: "pl", avatar_url: null },
        ],
      },
    ]);
    return open();
  }

  it("opens a card although they are not in my contacts", async () => {
    const view = await openStranger();

    expect(view.queryAllByText("Marek").length).toBeGreaterThan(0);
    expect(view.queryByTestId("contact-add")).not.toBeNull();
  });

  it("can be blocked from it", async () => {
    const view = await openStranger();

    // The screen ignores the tap until it knows whether Marek is already
    // blocked, so keep tapping until the question appears.
    await waitFor(async () => {
      await fireEvent.press(view.getByTestId("contact-block"));
      expect(alert).toHaveBeenCalled();
    });
    await confirmBlock();

    await waitFor(() => expect(mockBlock).toHaveBeenCalledWith("marek"));
  });
});
