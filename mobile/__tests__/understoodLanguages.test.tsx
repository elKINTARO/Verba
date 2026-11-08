import { fireEvent, render, within } from "@testing-library/react-native";
import React from "react";

const mockMutate = jest.fn();
let mockUser: Record<string, unknown>;
let mockIsError = false;

jest.mock("expo-router", () => ({
  useRouter: () => ({ push: jest.fn(), replace: jest.fn(), canGoBack: () => true }),
}));

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: mockUser }),
  useUpdateProfile: () => ({ mutate: mockMutate, error: null, isError: mockIsError }),
}));

import UnderstoodLanguagesScreen from "@/app/understood-languages";

const also = (view: ReturnType<typeof render> extends Promise<infer R> ? R : never) =>
  within(view.getByTestId("understood-languages"));

beforeEach(() => {
  mockMutate.mockClear();
  mockIsError = false;
  mockUser = { id: "me", reading_language: "uk", understood_languages: ["pl"] };
});

it("lists every language except the reading one", async () => {
  const view = await render(<UnderstoodLanguagesScreen />);
  const also = within(view.getByTestId("understood-languages"));

  expect(also.getAllByRole("checkbox")).toHaveLength(11);
  expect(also.queryByText("Українська")).toBeNull();
});

it("shows the reading language as the one selected radio", async () => {
  const view = await render(<UnderstoodLanguagesScreen />);
  const reading = within(view.getByTestId("reading-languages"));

  expect(reading.getAllByRole("radio")).toHaveLength(12);
  expect(reading.getAllByRole("radio", { selected: true })).toHaveLength(1);
});

it("changes the reading language when another radio row is tapped", async () => {
  const view = await render(<UnderstoodLanguagesScreen />);

  await fireEvent.press(within(view.getByTestId("reading-languages")).getByText("Polski"));

  expect(mockMutate).toHaveBeenCalledWith({ reading_language: "pl" });
});

it("shows the chosen languages ticked", async () => {
  const view = await render(<UnderstoodLanguagesScreen />);

  expect(also(view).getAllByRole("checkbox", { checked: true })).toHaveLength(1);
  expect(also(view).getByText("Polski")).toBeTruthy();
});

it("adds a language to the list when it is tapped", async () => {
  const view = await render(<UnderstoodLanguagesScreen />);

  await fireEvent.press(also(view).getByText("English"));

  expect(mockMutate).toHaveBeenCalledWith({ understood_languages: ["pl", "en"] });
});

it("takes a language off the list when a ticked one is tapped", async () => {
  const view = await render(<UnderstoodLanguagesScreen />);

  await fireEvent.press(also(view).getByText("Polski"));

  expect(mockMutate).toHaveBeenCalledWith({ understood_languages: [] });
});

it("keeps every tap when two come before the server has answered", async () => {
  const view = await render(<UnderstoodLanguagesScreen />);

  await fireEvent.press(also(view).getByText("English"));
  await fireEvent.press(also(view).getByText("Deutsch"));

  expect(mockMutate).toHaveBeenLastCalledWith(
    { understood_languages: ["pl", "en", "de"] },
  );
  expect(also(view).getAllByRole("checkbox", { checked: true })).toHaveLength(3);
});

it("does not undo taps still on their way when the server answers an earlier one", async () => {
  const view = await render(<UnderstoodLanguagesScreen />);
  await fireEvent.press(also(view).getByText("English"));
  await fireEvent.press(also(view).getByText("Deutsch"));

  mockUser = { ...mockUser, understood_languages: ["pl", "en"] };
  await view.rerender(<UnderstoodLanguagesScreen />);

  expect(also(view).getAllByRole("checkbox", { checked: true })).toHaveLength(3);
});

it("puts the ticks back as the server has them when a save is refused", async () => {
  const view = await render(<UnderstoodLanguagesScreen />);
  await fireEvent.press(also(view).getByText("English"));

  mockIsError = true;
  await view.rerender(<UnderstoodLanguagesScreen />);

  expect(also(view).getAllByRole("checkbox", { checked: true })).toHaveLength(1);
});

it("puts a language back on the list when changing the reading language is refused", async () => {
  const view = await render(<UnderstoodLanguagesScreen />);
  await fireEvent.press(within(view.getByTestId("reading-languages")).getByText("Polski"));
  expect(also(view).queryAllByRole("checkbox", { checked: true })).toHaveLength(0);

  mockIsError = true;
  await view.rerender(<UnderstoodLanguagesScreen />);

  expect(also(view).getAllByRole("checkbox", { checked: true })).toHaveLength(1);
});
