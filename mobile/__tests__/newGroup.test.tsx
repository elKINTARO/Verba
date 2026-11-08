import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render } from "@testing-library/react-native";
import React from "react";

const mockCreate = jest.fn();
const mockReplace = jest.fn();
let mockPending = false;

jest.mock("expo-router", () => ({
  Stack: { Screen: () => null },
  useRouter: () => ({ push: jest.fn(), back: jest.fn(), replace: mockReplace }),
}));

jest.mock("react-native-safe-area-context", () => ({
  useSafeAreaInsets: () => ({ top: 0, bottom: 0, left: 0, right: 0 }),
}));

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: { id: "me", display_name: "Me", reading_language: "uk" } }),
}));

jest.mock("@/hooks/useChats", () => ({
  useCreateGroup: () => ({ mutate: mockCreate, isPending: mockPending, isError: false }),
}));

jest.mock("@/hooks/useContacts", () => ({
  useContacts: () => ({
    isLoading: false,
    data: [
      { id: "u1", display_name: "Pierre", alias: null },
      { id: "u2", display_name: "Marek", alias: null },
    ],
  }),
}));

import NewGroupScreen from "@/app/group/new";

let client: QueryClient;

beforeEach(() => {
  mockCreate.mockReset();
  mockReplace.mockReset();
  mockPending = false;
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
});

const open = async () =>
  render(
    <QueryClientProvider client={client}>
      <NewGroupScreen />
    </QueryClientProvider>,
  );

type View = Awaited<ReturnType<typeof render>>;

const create = (view: View) => fireEvent.press(view.getByText("Створити групу"));

describe("creating a group", () => {
  it("sends the name and everyone ticked", async () => {
    const view = await open();
    await fireEvent.changeText(view.getByTestId("group-title"), "Реліз");
    await fireEvent.press(view.getByLabelText("Pierre"));
    await fireEvent.press(view.getByLabelText("Marek"));

    await create(view);

    expect(mockCreate).toHaveBeenCalledTimes(1);
    expect(mockCreate.mock.calls[0][0]).toEqual({
      title: "Реліз",
      userIds: ["u1", "u2"],
    });
  });

  it("refuses to send with nobody ticked — a group of one is not a group", async () => {
    const view = await open();
    await fireEvent.changeText(view.getByTestId("group-title"), "Сам");

    await create(view);

    expect(mockCreate).not.toHaveBeenCalled();
  });

  it("refuses to send without a name", async () => {
    const view = await open();
    await fireEvent.press(view.getByLabelText("Pierre"));

    await create(view);

    expect(mockCreate).not.toHaveBeenCalled();
  });

  it("treats a name of spaces as no name", async () => {
    const view = await open();
    await fireEvent.changeText(view.getByTestId("group-title"), "   ");
    await fireEvent.press(view.getByLabelText("Pierre"));

    await create(view);

    expect(mockCreate).not.toHaveBeenCalled();
  });

  it("treats a name of invisible characters as no name either", async () => {
    const view = await open();
    await fireEvent.changeText(view.getByTestId("group-title"), "\u200b\u200b");
    await fireEvent.press(view.getByLabelText("Pierre"));

    await create(view);

    expect(mockCreate).not.toHaveBeenCalled();
  });

  it("trims the name it sends", async () => {
    const view = await open();
    await fireEvent.changeText(view.getByTestId("group-title"), "  Обід  ");
    await fireEvent.press(view.getByLabelText("Pierre"));

    await create(view);

    expect(mockCreate.mock.calls[0][0].title).toBe("Обід");
  });

  it("un-ticking takes the person back out", async () => {
    const view = await open();
    await fireEvent.changeText(view.getByTestId("group-title"), "Реліз");
    await fireEvent.press(view.getByLabelText("Pierre"));
    await fireEvent.press(view.getByLabelText("Marek"));
    await fireEvent.press(view.getByLabelText("Pierre"));

    await create(view);

    expect(mockCreate.mock.calls[0][0].userIds).toEqual(["u2"]);
  });

  it("offers nothing to press twice while the first request is still going", async () => {
    mockPending = true;

    const view = await open();

    expect(view.queryByText("Створити групу")).toBeNull();
  });

  it("opens the new chat rather than leaving you on the picker", async () => {
    const view = await open();
    await fireEvent.changeText(view.getByTestId("group-title"), "Реліз");
    await fireEvent.press(view.getByLabelText("Pierre"));
    await create(view);

    mockCreate.mock.calls[0][1].onSuccess({ id: "c9" });

    expect(mockReplace).toHaveBeenCalledWith("/chat/c9");
  });
});
