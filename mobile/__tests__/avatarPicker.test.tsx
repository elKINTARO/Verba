import { fireEvent, render } from "@testing-library/react-native";
import React from "react";

const mockMutate = jest.fn();
let mockPreset: number | null = null;

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: { id: "me", display_name: "Олена Коваль", avatar_preset: mockPreset } }),
  useUpdateProfile: () => ({ mutate: mockMutate }),
}));

import { AvatarPicker } from "@/components/AvatarPicker";

beforeEach(() => {
  mockMutate.mockReset();
  mockPreset = null;
});

it("offers initials and every drawing the app ships", async () => {
  const view = await render(<AvatarPicker name="Олена Коваль" />);

  expect(view.getByTestId("avatar-choice-0")).toBeTruthy();
  expect(view.getByTestId("avatar-choice-14")).toBeTruthy();
  expect(view.queryByTestId("avatar-choice-15")).toBeNull();
});

it("marks initials as chosen until a drawing is picked", async () => {
  const view = await render(<AvatarPicker name="Олена Коваль" />);

  expect(view.getByTestId("avatar-choice-0").props.accessibilityState).toEqual({ selected: true });
  expect(view.getByTestId("avatar-choice-4").props.accessibilityState).toEqual({ selected: false });
});

it("saves a drawing the moment it is tapped", async () => {
  const view = await render(<AvatarPicker name="Олена Коваль" />);

  await fireEvent.press(view.getByTestId("avatar-choice-4"));

  expect(mockMutate).toHaveBeenCalledWith({ avatar_preset: 4 });
});

it("goes back to initials with zero, and leaves the chosen one alone", async () => {
  mockPreset = 4;
  const view = await render(<AvatarPicker name="Олена Коваль" />);

  await fireEvent.press(view.getByTestId("avatar-choice-4"));
  expect(mockMutate).not.toHaveBeenCalled();

  await fireEvent.press(view.getByTestId("avatar-choice-0"));
  expect(mockMutate).toHaveBeenCalledWith({ avatar_preset: 0 });
});
