import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, waitFor, within } from "@testing-library/react-native";
import React from "react";

import { chatTitle } from "@/hooks/useChats";
import { languageBadge } from "@/i18n/languageNames";

const mockBack = jest.fn();
const mockReplace = jest.fn();
jest.mock("expo-router", () => ({
  Stack: { Screen: () => null },
  useLocalSearchParams: () => ({ userId: "pierre" }),
  useRouter: () => ({
    push: jest.fn(),
    back: mockBack,
    replace: mockReplace,
    canGoBack: () => true,
  }),
}));

jest.mock("react-native-safe-area-context", () => ({
  useSafeAreaInsets: () => ({ top: 0, bottom: 0, left: 0, right: 0 }),
}));

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: { id: "me", display_name: "Me", reading_language: "uk" } }),
}));

let mockAlias: string | null = null;
let mockContacts: unknown[] | null = null;
const mockAdd = jest.fn();
const mockRename = jest.fn();
const mockRemove = jest.fn();
jest.mock("@/services/contacts", () => ({
  contactsService: {
    list: async () => ({
      contacts: mockContacts ?? [
        {
          id: "pierre",
          display_name: "Pierre Dubois",
          alias: mockAlias,
          phone: "+33612345678",
          reading_language: "fr",
          avatar_url: null,
          is_contact: true,
        },
      ],
    }),
    findByPhone: jest.fn(),
    add: (id: string, phone: string | null) => mockAdd(id, phone),
    rename: (id: string, alias: string | null) => mockRename(id, alias),
    remove: (id: string) => mockRemove(id),
  },
}));

jest.mock("@/services/blocks", () => ({
  blocksService: { list: async () => [], block: jest.fn(), unblock: jest.fn() },
}));

const mockDeleteChat = jest.fn();
jest.mock("@/hooks/useChats", () => {
  const actual = jest.requireActual("@/hooks/useChats");
  return {
    ...actual,
    useChats: () => ({
      data: [
        {
          id: "group-1",
          type: "group",
          title: "Реліз",
          participants: [{ id: "me" }, { id: "pierre" }, { id: "marek" }],
        },
        { id: "chat-1", type: "direct", participants: [{ id: "me" }, { id: "pierre" }] },
      ],
    }),
    useOpenDirectChat: () => ({ mutate: jest.fn(), isPending: false }),
    useDeleteChat: () => ({ mutate: mockDeleteChat }),
  };
});

import ContactScreen from "@/app/contact/[userId]";

let client: QueryClient;

beforeEach(() => {
  mockAlias = null;
  mockContacts = null;
  mockBack.mockClear();
  mockAdd.mockReset().mockResolvedValue({});
  mockRename.mockReset().mockResolvedValue({});
  mockRemove.mockReset().mockResolvedValue(null);
  mockDeleteChat.mockClear();
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
});

afterEach(() => client.clear());

async function open() {
  const view = render(
    <QueryClientProvider client={client}>
      <ContactScreen />
    </QueryClientProvider>,
  );
  const rendered = await view;
  await waitFor(() => expect(rendered.queryByTestId("contact-phone-value")).not.toBeNull());
  return rendered;
}

it("shows their number and the language they read in", async () => {
  const view = await open();

  expect(view.getByTestId("contact-phone-value").props.children).toBe("+33 6 12 34 56 78");
  expect(view.getByTestId("contact-language-value").props.children).toBe("🇫🇷 Français");
});

it("names the language the same way every other screen does", async () => {
  const view = await open();

  const shown = view.getByTestId("contact-language-value").props.children as string;
  expect(shown).toBe(languageBadge("fr"));
  expect(shown).not.toMatch(/^[a-zа-яіїєґ]/);
});

it("saves the name I chose for them", async () => {
  const view = await open();

  await fireEvent.press(view.getByTestId("contact-rename"));
  await fireEvent.changeText(view.getByTestId("alias-input"), "Бухгалтер");
  await fireEvent.press(view.getByTestId("alias-save"));

  expect(mockRename).toHaveBeenCalledWith("pierre", "Бухгалтер");
});

it("treats a blank name as going back to their own", async () => {
  mockAlias = "Бухгалтер";
  const view = await open();

  await fireEvent.press(view.getByTestId("contact-rename"));
  await fireEvent.changeText(view.getByTestId("alias-input"), "   ");
  await fireEvent.press(view.getByTestId("alias-save"));

  expect(mockRename).toHaveBeenCalledWith("pierre", null);
});

it("shows my name for them, and theirs underneath so it is not lost", async () => {
  mockAlias = "Бухгалтер";
  const view = await open();

  expect(view.queryByText("Бухгалтер")).not.toBeNull();
  expect(view.queryByText(/Pierre Dubois/)).not.toBeNull();
});

it("asks before removing, and can keep the conversation", async () => {
  const view = await open();

  await fireEvent.press(view.getByTestId("contact-remove"));
  expect(mockRemove).not.toHaveBeenCalled();

  await fireEvent.press(view.getByText("Видалити контакт, чат залишити"));

  expect(mockRemove).toHaveBeenCalledWith("pierre");
  expect(mockDeleteChat).not.toHaveBeenCalled();
  expect(mockBack).toHaveBeenCalled();
});

it("removes the chat for me alone when asked to take it too", async () => {
  const view = await open();

  await fireEvent.press(view.getByTestId("contact-remove"));
  await fireEvent.press(view.getByText("Видалити разом із чатом"));

  expect(mockDeleteChat).toHaveBeenCalledWith({ chatId: "chat-1", scope: "me" });
  expect(mockDeleteChat).toHaveBeenCalledTimes(1);
});

it("never takes a group you share with them", async () => {
  const view = await open();

  await fireEvent.press(view.getByTestId("contact-remove"));
  await fireEvent.press(view.getByText("Видалити разом із чатом"));

  expect(mockDeleteChat).not.toHaveBeenCalledWith(
    expect.objectContaining({ chatId: "group-1" }),
  );
});

describe("getting back out", () => {
  it("has a back arrow — the app draws no header, so nothing else offers one", async () => {
    const view = await open();

    await fireEvent.press(view.getByTestId("screen-back"));

    expect(mockBack).toHaveBeenCalled();
  });

  it("has one on the not-found screen too, where there is nothing else to tap", async () => {
    mockContacts = [];
    const view = await render(
      <QueryClientProvider client={client}>
        <ContactScreen />
      </QueryClientProvider>,
    );
    await waitFor(() => expect(view.queryByText("Контакт недоступний")).not.toBeNull());

    await fireEvent.press(view.getByTestId("screen-back"));

    expect(mockBack).toHaveBeenCalled();
  });
});

describe("the danger actions read as one group", () => {
  it("puts remove and block in a single card, apart from the harmless rows", async () => {
    const view = await open();

    const groups = view.getAllByTestId("settings-group");
    const holding = (id: string) => groups.filter((g) => within(g).queryByTestId(id));

    expect(holding("contact-remove")).toHaveLength(1);
    expect(holding("contact-remove")[0]).toBe(holding("contact-block")[0]);
    expect(holding("contact-rename")[0]).not.toBe(holding("contact-remove")[0]);
  });
});

describe("someone found by number, not yet added", () => {
  const FOUND = {
    id: "pierre",
    display_name: "Pierre Dubois",
    alias: null,
    phone: "+33612345678",
    reading_language: "fr",
    avatar_url: null,
    is_contact: false,
  };

  async function openFromLookup() {
    mockContacts = [];
    client.setQueryData(["phone-lookup", "33612345678"], { people: [FOUND] });
    const view = render(
      <QueryClientProvider client={client}>
        <ContactScreen />
      </QueryClientProvider>,
    );
    const rendered = await view;
    await waitFor(() => expect(rendered.queryByTestId("contact-phone-value")).not.toBeNull());
    return rendered;
  }

  it("still opens their card — that is the screen the button was for", async () => {
    const view = await openFromLookup();

    expect(view.queryByText("Pierre Dubois")).not.toBeNull();
    expect(view.getByTestId("contact-phone-value").props.children).toBe("+33 6 12 34 56 78");
  });

  it("offers adding them, not renaming or removing a contact they are not", async () => {
    const view = await openFromLookup();

    expect(view.queryByTestId("contact-add")).not.toBeNull();
    expect(view.queryByTestId("contact-rename")).toBeNull();
    expect(view.queryByTestId("contact-remove")).toBeNull();
  });
});

describe("someone I only share a chat with", () => {
  async function openFromChat() {
    mockContacts = [];
    client.setQueryData(
      ["chats"],
      [
        {
          id: "chat-1",
          participants: [
            { id: "me", display_name: "Me", reading_language: "uk" },
            { id: "pierre", display_name: "Pierre Dubois", reading_language: "fr", avatar_url: null },
          ],
        },
      ],
    );
    const rendered = await render(
      <QueryClientProvider client={client}>
        <ContactScreen />
      </QueryClientProvider>,
    );
    await waitFor(() => expect(rendered.queryByText("Pierre Dubois")).not.toBeNull());
    return rendered;
  }

  it("opens their card from the chat header, not a dead end", async () => {
    const view = await openFromChat();

    expect(view.queryByText("Pierre Dubois")).not.toBeNull();
    expect(view.queryByTestId("contact-add")).not.toBeNull();
  });

  it("shows no number, because sharing a chat does not hand you one", async () => {
    const view = await openFromChat();

    expect(view.getByTestId("contact-phone-value").props.children).toBe("—");
  });

  it("claims no number when adding them, so the server keeps withholding it", async () => {
    const view = await openFromChat();

    await fireEvent.press(view.getByTestId("contact-add"));

    expect(mockAdd).toHaveBeenCalledWith("pierre", null);
  });

  it("still says which language they read in — the useful part here", async () => {
    const view = await openFromChat();

    expect(view.queryByText(/Французька|French|français/i)).not.toBeNull();
  });
});

describe("the name I chose travels with the person", () => {
  const chat = {
    title: null,
    type: "direct",
    participants: [
      { id: "me", display_name: "Me" },
      { id: "pierre", display_name: "Pierre Dubois" },
    ],
  };
  const t = () => "—";

  it("replaces their own name in the chat list and header", () => {
    const aliases = new Map([["pierre", "Бухгалтер"]]);

    expect(chatTitle(chat, "me", t, aliases)).toBe("Бухгалтер");
  });

  it("falls back to their own name when I never renamed them", () => {
    expect(chatTitle(chat, "me", t, new Map())).toBe("Pierre Dubois");
    expect(chatTitle(chat, "me", t)).toBe("Pierre Dubois");
  });

  it("never renames me to myself", () => {
    const aliases = new Map([["me", "Should not appear"]]);

    expect(chatTitle(chat, "me", t, aliases)).toBe("Pierre Dubois");
  });
});
