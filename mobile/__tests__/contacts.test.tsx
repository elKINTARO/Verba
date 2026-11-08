import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, waitFor } from "@testing-library/react-native";
import React from "react";
import { Keyboard } from "react-native";

const mockPush = jest.fn();
let mockLeaveTab: (() => void) | undefined;
jest.mock("expo-router", () => ({
  useRouter: () => ({ push: mockPush, replace: jest.fn(), back: jest.fn() }),
  useFocusEffect: (callback: () => (() => void) | void) => {
    const react = jest.requireActual("react");
    react.useEffect(() => {
      const cleanup = callback();
      mockLeaveTab = typeof cleanup === "function" ? cleanup : undefined;
      return cleanup;
    }, [callback]);
  },
}));

const mockList = jest.fn();
const mockFind = jest.fn();
const mockAdd = jest.fn();
const mockRemove = jest.fn();
jest.mock("@/services/contacts", () => ({
  contactsService: {
    list: () => mockList(),
    findByPhone: (phone: string) => mockFind(phone),
    add: (id: string, phone: string | null) => mockAdd(id, phone),
    rename: jest.fn(),
    remove: (id: string) => mockRemove(id),
  },
}));

const mockOpenChat = jest.fn();
const mockDeleteChat = jest.fn();
jest.mock("@/hooks/useChats", () => ({
  useChats: () => ({
    data: [
      {
        id: "group-1",
        type: "group",
        title: "Реліз",
        participants: [{ id: "me" }, { id: "pierre" }, { id: "marek" }],
      },
      {
        id: "chat-1",
        type: "direct",
        participants: [{ id: "me" }, { id: "pierre" }],
      },
    ],
  }),
  useOpenDirectChat: () => ({ mutate: mockOpenChat, isPending: false }),
  useDeleteChat: () => ({ mutate: mockDeleteChat }),
}));

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: { id: "me", display_name: "Me", reading_language: "uk" } }),
}));

import ContactsScreen from "@/app/(app)/contacts";

const PIERRE = {
  id: "pierre",
  display_name: "Pierre Dubois",
  alias: null,
  phone: "+33612345678",
  reading_language: "fr",
  avatar_url: null,
  is_contact: false,
};

let client: QueryClient;

beforeEach(() => {
  mockLeaveTab = undefined;
  mockPush.mockClear();
  mockOpenChat.mockClear();
  mockDeleteChat.mockClear();
  mockAdd.mockReset().mockResolvedValue({ ...PIERRE, is_contact: true });
  mockRemove.mockReset().mockResolvedValue(null);
  mockList.mockReset().mockResolvedValue({ contacts: [] });
  mockFind.mockReset().mockResolvedValue({ people: [PIERRE] });
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
});

afterEach(() => client.clear());

async function open() {
  return render(
    <QueryClientProvider client={client}>
      <ContactsScreen />
    </QueryClientProvider>,
  );
}

async function openLookup(view: Awaited<ReturnType<typeof open>>) {
  if (!view.queryByTestId("contact-phone")) {
    await fireEvent.press(view.getByTestId("contact-lookup-toggle"));
  }
}

async function type(view: Awaited<ReturnType<typeof open>>, digits: string) {
  await openLookup(view);
  await fireEvent.changeText(view.getByTestId("contact-phone"), digits);
}

it("starts empty and says how to find someone", async () => {
  const view = await open();

  await waitFor(() => expect(view.queryByText("Тут ще нікого немає")).not.toBeNull());
  expect(view.queryByText("Знайдіть колегу за номером телефону")).not.toBeNull();
});

it("does not ask the server for a couple of digits", async () => {
  const view = await open();

  await type(view, "12");

  await new Promise((resolve) => setTimeout(resolve, 150));
  expect(mockFind).not.toHaveBeenCalled();
});

it("finds someone by their number and shows it next to their name", async () => {
  const view = await open();

  await type(view, "612345678");

  await waitFor(() => expect(view.queryByText("Pierre Dubois")).not.toBeNull());
  expect(view.queryByText("+33 6 12 34 56 78")).not.toBeNull();
});

it("sends the number in full international form, not as typed", async () => {
  const view = await open();

  await type(view, "+33 6 12 34 56 78");

  await waitFor(() => expect(mockFind).toHaveBeenCalled());
  expect(mockFind.mock.calls.at(-1)?.[0]).toBe("33612345678");
});

it("says so when nobody has that number", async () => {
  mockFind.mockResolvedValue({ people: [] });
  const view = await open();

  await type(view, "612345678");

  await waitFor(() => expect(view.queryByText("Немає нікого з таким номером")).not.toBeNull());
});

it("says a failed lookup failed, not that nobody was found", async () => {
  mockFind.mockRejectedValue(new Error("offline"));
  const view = await open();

  await type(view, "612345678");

  await waitFor(() => expect(view.queryByText("Не вдалося виконати пошук")).not.toBeNull());
});

it("offers writing to them before they are a contact", async () => {
  const view = await open();
  await type(view, "612345678");
  await waitFor(() => expect(view.queryByTestId("person-message")).not.toBeNull());

  await fireEvent.press(view.getByTestId("person-message"));

  expect(mockOpenChat).toHaveBeenCalledWith("pierre", expect.anything());
});

it("adds them to the address book, passing back the number they were found by", async () => {
  const view = await open();
  await type(view, "612345678");
  await waitFor(() => expect(view.queryByTestId("contact-add")).not.toBeNull());

  await fireEvent.press(view.getByTestId("contact-add"));

  expect(mockAdd).toHaveBeenCalledWith("pierre", "+33612345678");
});

it("offers no add button for someone already in the book", async () => {
  mockFind.mockResolvedValue({ people: [{ ...PIERRE, is_contact: true }] });
  const view = await open();

  await type(view, "612345678");

  await waitFor(() => expect(view.queryByTestId("person-message")).not.toBeNull());
  expect(view.queryByTestId("contact-add")).toBeNull();
});

it("opens the person's card on a plain tap", async () => {
  const view = await open();
  await type(view, "612345678");
  await waitFor(() => expect(view.queryByTestId("person-row")).not.toBeNull());

  await fireEvent.press(view.getByTestId("person-row"));

  expect(mockPush).toHaveBeenCalledWith("/contact/pierre");
});

describe("removing a contact", () => {
  async function startRemoval() {
    mockList.mockResolvedValue({ contacts: [{ ...PIERRE, is_contact: true }] });
    const view = await open();
    await waitFor(() => expect(view.queryByTestId("person-row")).not.toBeNull());
    await fireEvent(view.getByTestId("person-row"), "longPress");
    await waitFor(() => expect(view.queryByText("Видалити цей контакт?")).not.toBeNull());
    return view;
  }

  it("asks first, rather than removing on the tap", async () => {
    const view = await startRemoval();

    expect(mockRemove).not.toHaveBeenCalled();
    expect(view.queryByText("Видалити контакт, чат залишити")).not.toBeNull();
    expect(view.queryByText("Видалити разом із чатом")).not.toBeNull();
  });

  it("can drop the contact and keep the conversation", async () => {
    const view = await startRemoval();

    await fireEvent.press(view.getByText("Видалити контакт, чат залишити"));

    expect(mockRemove).toHaveBeenCalledWith("pierre");
    expect(mockDeleteChat).not.toHaveBeenCalled();
  });

  it("removes the chat only for me when asked to take it too", async () => {
    const view = await startRemoval();

    await fireEvent.press(view.getByText("Видалити разом із чатом"));

    expect(mockRemove).toHaveBeenCalledWith("pierre");
    expect(mockDeleteChat).toHaveBeenCalledWith({ chatId: "chat-1", scope: "me" });
  });

  it("never takes a group you share with them", async () => {
    const view = await startRemoval();

    await fireEvent.press(view.getByText("Видалити разом із чатом"));

    expect(mockDeleteChat).toHaveBeenCalledTimes(1);
    expect(mockDeleteChat).not.toHaveBeenCalledWith(
      expect.objectContaining({ chatId: "group-1" }),
    );
  });
});

it("forgets the typed number when you leave the tab", async () => {
  const view = await open();
  await type(view, "612345678");
  await waitFor(() => expect(view.queryByText("Pierre Dubois")).not.toBeNull());

  await act(async () => mockLeaveTab?.());

  expect(view.queryByTestId("contact-phone")).toBeNull();
  await waitFor(() => expect(view.queryByText("Тут ще нікого немає")).not.toBeNull());
});

describe("the number pad, which has no key of its own to close it", () => {
  it("gets a Done button above it that puts it away", async () => {
    const dismiss = jest.spyOn(Keyboard, "dismiss").mockImplementation(() => {});
    const view = await open();
    await openLookup(view);

    const field = view.getByTestId("contact-phone");
    expect(field.props.inputAccessoryViewID).toEqual(expect.any(String));

    await fireEvent.press(view.getByTestId("contact-phone-done"));
    expect(dismiss).toHaveBeenCalledTimes(1);
    dismiss.mockRestore();
  });

  it("goes away when the list is scrolled, whatever is showing", async () => {
    const view = await open();
    expect((await view.findByTestId("contacts-list")).props.keyboardDismissMode).toBe("on-drag");

    await type(view, "671234567");
    expect((await view.findByTestId("contacts-list")).props.keyboardDismissMode).toBe("on-drag");
  });
});


describe("the address book itself", () => {
  const people = [
    { ...PIERRE, id: "dmytro", display_name: "Дмитро Бойко", phone: "+380665678901", reading_language: "uk", is_contact: true },
    { ...PIERRE, id: "andriy", display_name: "Андрій Мельник", phone: "+380672345678", reading_language: "uk", is_contact: true },
    { ...PIERRE, id: "julia", display_name: "Джулія Россі", phone: "+393456789012", reading_language: "it", is_contact: true },
  ];

  it("groups people under the first letter of their name and counts them", async () => {
    mockList.mockResolvedValue({ contacts: people });
    const view = await open();

    await waitFor(() => expect(view.queryByText("Андрій Мельник")).not.toBeNull());
    expect(view.queryByText("А")).not.toBeNull();
    expect(view.queryAllByText("Д")).toHaveLength(1);
    expect(view.getByTestId("contacts-count")).toHaveTextContent("Контактів: 3");
  });

  it("filters by name as you type", async () => {
    mockList.mockResolvedValue({ contacts: people });
    const view = await open();
    await waitFor(() => expect(view.queryByText("Андрій Мельник")).not.toBeNull());

    await fireEvent.changeText(view.getByTestId("contact-search"), "бойко");

    expect(view.queryByText("Дмитро Бойко")).not.toBeNull();
    expect(view.queryByText("Андрій Мельник")).toBeNull();
  });

  it("says nothing matched, not that the book is empty, when a search finds no one", async () => {
    mockList.mockResolvedValue({ contacts: people });
    const view = await open();
    await waitFor(() => expect(view.queryByText("Андрій Мельник")).not.toBeNull());

    await fireEvent.changeText(view.getByTestId("contact-search"), "zzz");

    expect(view.getByTestId("contacts-no-match")).toHaveTextContent("Нічого не знайдено");
    expect(view.queryByText("Тут ще нікого немає")).toBeNull();
  });

  it("gives letters without case their own section and sends digits and emoji to #", async () => {
    mockList.mockResolvedValue({
      contacts: [
        { ...PIERRE, id: "a", display_name: "أحمد", is_contact: true },
        { ...PIERRE, id: "b", display_name: "🙂 Smile", is_contact: true },
        { ...PIERRE, id: "c", display_name: "7 Eleven", is_contact: true },
      ],
    });
    const view = await open();

    await waitFor(() => expect(view.queryByText("أحمد")).not.toBeNull());
    expect(view.queryAllByText("أ").length).toBeGreaterThan(0);
    expect(view.queryAllByText("#")).toHaveLength(1);
  });

  it("marks only the people who read another language than me", async () => {
    mockList.mockResolvedValue({ contacts: people });
    const view = await open();

    await waitFor(() => expect(view.queryByText("Андрій Мельник")).not.toBeNull());

    expect(view.getAllByTestId("person-language")).toHaveLength(1);
    expect(view.queryByText("IT")).not.toBeNull();
  });
});
