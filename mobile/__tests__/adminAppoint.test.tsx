import { fireEvent, render, waitFor } from "@testing-library/react-native";
import React from "react";

import { ApiError } from "@/services/api";

const mockAppoint = jest.fn();
let mockIsAdmin = true;

jest.mock("expo-router", () => ({
  useRouter: () => ({ back: jest.fn(), replace: jest.fn(), canGoBack: () => true }),
  Redirect: () => null,
}));

jest.mock("react-native-safe-area-context", () => ({
  useSafeAreaInsets: () => ({ top: 0, bottom: 0, left: 0, right: 0 }),
}));

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: { id: "me", reading_language: "uk", is_admin: mockIsAdmin } }),
}));

jest.mock("@/services/admin", () => ({ adminService: { appoint: (phone: string) => mockAppoint(phone) } }));

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

import AdminAppointScreen from "@/app/admin/appoint";

let client: QueryClient;

beforeEach(() => {
  mockAppoint.mockReset();
  mockIsAdmin = true;
  client = new QueryClient({ defaultOptions: { mutations: { retry: false } } });
});

const open = () =>
  render(
    <QueryClientProvider client={client}>
      <AdminAppointScreen />
    </QueryClientProvider>,
  );

it("sends the number in full international form and says it worked", async () => {
  mockAppoint.mockResolvedValue(null);
  const view = await open();

  await fireEvent.changeText(view.getByTestId("appoint-phone"), "671234567");
  await fireEvent.press(view.getByText("Призначити"));

  await waitFor(() => expect(view.getByTestId("appoint-done")).toBeTruthy());
  expect(mockAppoint).toHaveBeenCalledWith("+380671234567");
});

it("says plainly when nobody has that number yet", async () => {
  mockAppoint.mockRejectedValue(new ApiError(404, "not_found", "no account with this number"));
  const view = await open();

  await fireEvent.changeText(view.getByTestId("appoint-phone"), "671234567");
  await fireEvent.press(view.getByText("Призначити"));

  await waitFor(() =>
    expect(view.getByTestId("appoint-error")).toHaveTextContent("З цим номером ще ніхто не зареєструвався."),
  );
  expect(view.queryByTestId("appoint-done")).toBeNull();
});

it("clears the old answer as soon as the number is edited", async () => {
  mockAppoint.mockRejectedValue(new ApiError(404, "not_found", "no account"));
  const view = await open();
  await fireEvent.changeText(view.getByTestId("appoint-phone"), "671234567");
  await fireEvent.press(view.getByText("Призначити"));
  await waitFor(() => expect(view.getByTestId("appoint-error")).toBeTruthy());

  await fireEvent.changeText(view.getByTestId("appoint-phone"), "67123456");

  expect(view.queryByTestId("appoint-error")).toBeNull();
});

it("does not send half a number", async () => {
  const view = await open();

  await fireEvent.changeText(view.getByTestId("appoint-phone"), "6712");
  await fireEvent.press(view.getByText("Призначити"));

  expect(mockAppoint).not.toHaveBeenCalled();
});
