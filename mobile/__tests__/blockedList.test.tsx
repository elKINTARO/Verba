import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, waitFor } from "@testing-library/react-native";
import React from "react";

jest.mock("expo-router", () => ({
  useRouter: () => ({ push: jest.fn(), back: jest.fn(), replace: jest.fn(), canGoBack: () => true }),
}));

jest.mock("react-native-safe-area-context", () => ({
  useSafeAreaInsets: () => ({ top: 0, bottom: 0, left: 0, right: 0 }),
}));

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: { id: "me", display_name: "Me", reading_language: "uk" } }),
}));

jest.mock("@/hooks/useContacts", () => ({
  useAliases: () => new Map([["pierre", "Бухгалтер"]]),
}));

let mockBlocked: unknown[] = [];
let mockListFails = false;
const mockUnblock = jest.fn();
jest.mock("@/services/blocks", () => ({
  blocksService: {
    list: async () => {
      if (mockListFails) throw new Error("down");
      return mockBlocked;
    },
    block: jest.fn(),
    unblock: (id: string) => mockUnblock(id),
  },
}));

import BlockedScreen from "@/app/blocked";

const PIERRE = { id: "pierre", display_name: "Pierre", reading_language: "fr", avatar_url: null };
const MAREK = { id: "marek", display_name: "Marek", reading_language: "pl", avatar_url: null };

let client: QueryClient;

beforeEach(() => {
  mockBlocked = [PIERRE, MAREK];
  mockListFails = false;
  mockUnblock.mockReset().mockResolvedValue(null);
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
});

afterEach(() => client.clear());

const open = async () =>
  render(
    <QueryClientProvider client={client}>
      <BlockedScreen />
    </QueryClientProvider>,
  );

it("lists everyone I blocked, under the name I know them by", async () => {
  const view = await open();

  await waitFor(() => expect(view.queryByTestId("blocked-row-pierre")).not.toBeNull());
  expect(view.queryByText("Бухгалтер")).not.toBeNull();
  expect(view.queryByText("Marek")).not.toBeNull();
  expect(view.queryByText("Pierre")).toBeNull();
});

it("unblocks the one I tap and no other", async () => {
  const view = await open();
  await waitFor(() => expect(view.queryByTestId("unblock-marek")).not.toBeNull());

  await fireEvent.press(view.getByTestId("unblock-marek"));

  await waitFor(() => expect(mockUnblock).toHaveBeenCalledWith("marek"));
  expect(mockUnblock).toHaveBeenCalledTimes(1);
});

it("takes the person off the list once they are unblocked", async () => {
  const view = await open();
  await waitFor(() => expect(view.queryByTestId("unblock-marek")).not.toBeNull());
  mockBlocked = [PIERRE];

  await fireEvent.press(view.getByTestId("unblock-marek"));

  await waitFor(() => expect(view.queryByTestId("blocked-row-marek")).toBeNull());
  expect(view.queryByTestId("blocked-row-pierre")).not.toBeNull();
});

it("says there is nobody, rather than showing an empty page", async () => {
  mockBlocked = [];
  const view = await open();

  await waitFor(() => expect(view.queryByTestId("blocked-empty")).not.toBeNull());
});

it("says so when the list could not be loaded, and does not claim it is empty", async () => {
  mockListFails = true;
  const view = await open();

  await waitFor(() => expect(view.queryByTestId("blocked-error")).not.toBeNull());
  expect(view.queryByTestId("blocked-empty")).toBeNull();
});

it("names the person on each unblock button for a screen reader", async () => {
  const view = await open();
  await waitFor(() => expect(view.queryByTestId("unblock-marek")).not.toBeNull());

  expect(view.getByLabelText("Розблокувати: Marek")).toBeTruthy();
  expect(view.getByLabelText("Розблокувати: Бухгалтер")).toBeTruthy();
});
