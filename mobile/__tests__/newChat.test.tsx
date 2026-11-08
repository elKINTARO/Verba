import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render } from "@testing-library/react-native";
import React from "react";

import { matchContacts } from "@/app/new-chat";
import type { ContactPerson } from "@/types/contact";

const mockOpen = jest.fn();
const mockPush = jest.fn();
const mockReplace = jest.fn();
let mockContacts: Partial<ContactPerson>[] = [
  { id: "u1", display_name: "Pierre Dubois", alias: null },
  { id: "u2", display_name: "Marek Nowak", alias: null },
];
let mockError = false;

jest.mock("expo-router", () => ({
  Stack: { Screen: () => null },
  useRouter: () => ({ push: mockPush, back: jest.fn(), replace: mockReplace }),
}));

jest.mock("react-native-safe-area-context", () => ({
  useSafeAreaInsets: () => ({ top: 0, bottom: 0, left: 0, right: 0 }),
}));

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: { id: "me", display_name: "Me", reading_language: "uk" } }),
}));

jest.mock("@/hooks/useChats", () => ({
  useOpenDirectChat: () => ({ mutate: mockOpen }),
}));

jest.mock("@/hooks/useContacts", () => ({
  useContacts: () => ({ isLoading: false, isError: mockError, data: mockContacts }),
}));

import NewChatScreen from "@/app/new-chat";

let client: QueryClient;

beforeEach(() => {
  mockOpen.mockReset();
  mockPush.mockReset();
  mockReplace.mockReset();
  mockError = false;
  mockContacts = [
    { id: "u1", display_name: "Pierre Dubois", alias: null },
    { id: "u2", display_name: "Marek Nowak", alias: null },
  ];
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
});

const open = async () =>
  render(
    <QueryClientProvider client={client}>
      <NewChatScreen />
    </QueryClientProvider>,
  );

describe("the new-chat screen", () => {
  it("lists your contacts", async () => {
    const view = await open();

    expect(view.getAllByTestId("new-chat-person")).toHaveLength(2);
  });

  it("opens a chat with whoever you tap, and does not leave the picker on the stack", async () => {
    const view = await open();

    await fireEvent.press(view.getByLabelText("Pierre Dubois"));

    expect(mockOpen).toHaveBeenCalledWith("u1", expect.anything());
    mockOpen.mock.calls[0][1].onSuccess({ id: "c7" });
    expect(mockReplace).toHaveBeenCalledWith("/chat/c7");
  });

  it("offers the group row above the people", async () => {
    const view = await open();

    await fireEvent.press(view.getByTestId("new-group-row"));

    expect(mockPush).toHaveBeenCalledWith("/group/new");
  });

  it("narrows the list as you type", async () => {
    const view = await open();

    await fireEvent.changeText(view.getByTestId("contact-search"), "mar");

    expect(view.getAllByTestId("new-chat-person")).toHaveLength(1);
    expect(view.queryByText("Marek Nowak")).not.toBeNull();
  });

  it("says nobody matched rather than showing an empty screen", async () => {
    const view = await open();

    await fireEvent.changeText(view.getByTestId("contact-search"), "zzz");

    expect(view.queryByText("Нікого не знайдено")).not.toBeNull();
  });

  it("clearing the search brings everyone back", async () => {
    const view = await open();
    await fireEvent.changeText(view.getByTestId("contact-search"), "zzz");

    await fireEvent.press(view.getByTestId("contact-search-clear"));

    expect(view.getAllByTestId("new-chat-person")).toHaveLength(2);
  });

  it("keeps the group row reachable while the search matches nobody", async () => {
    const view = await open();

    await fireEvent.changeText(view.getByTestId("contact-search"), "zzz");

    expect(view.queryByTestId("new-group-row")).not.toBeNull();
  });

  it("says the list failed rather than pretending you have no contacts", async () => {
    mockContacts = [];
    mockError = true;
    const view = await open();

    expect(view.queryByText("Нікого не знайдено")).toBeNull();
  });
});

describe("matching a contact by name", () => {
  const people = [
    { id: "u1", display_name: "Pierre Dubois", alias: null },
    { id: "u2", display_name: "Marek Nowak", alias: "Шеф" },
  ] as ContactPerson[];

  it("ignores case", () => {
    expect(matchContacts(people, "PIERRE").map((p) => p.id)).toEqual(["u1"]);
  });

  it("matches the middle of a name, not only the start", () => {
    expect(matchContacts(people, "nowak").map((p) => p.id)).toEqual(["u2"]);
  });

  it("finds someone by the name you renamed them to", () => {
    expect(matchContacts(people, "шеф").map((p) => p.id)).toEqual(["u2"]);
  });

  it("still finds them by their real name after you renamed them", () => {
    expect(matchContacts(people, "marek").map((p) => p.id)).toEqual(["u2"]);
  });

  it("treats a query of spaces as no query", () => {
    expect(matchContacts(people, "   ")).toHaveLength(2);
  });
});
