import { fireEvent, render, within } from "@testing-library/react-native";
import React from "react";

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: { id: "me", reading_language: "uk" } }),
}));

import { STYLE_ICON, StylePicker } from "@/components/StylePicker";
import { lightColors } from "@/constants/theme";

it("puts each style's icon, in the text colour, beside its name", async () => {
  const view = await render(
    <StylePicker visible value="auto" onSelect={() => {}} onClose={() => {}} />,
  );

  for (const [style, name] of [
    ["auto", "Нейтральний"],
    ["business", "Офіційний"],
    ["casual", "Дружній"],
    ["blunt", "Злий"],
    ["gentle", "Ніжний"],
  ]) {
    expect(view.getByTestId(`style-icon-${style}`).props.color).toBe(lightColors.text);
    expect(within(view.getByTestId(`style-option-${style}`)).queryByText(new RegExp(`^${name} · `))).not.toBeNull();
  }
});

it("lists the five styles in the designed order and marks only the chosen one", async () => {
  const onSelect = jest.fn();
  const view = await render(
    <StylePicker visible value="gentle" onSelect={onSelect} onClose={() => {}} />,
  );

  const order = view.getAllByTestId(/^style-option-/).map((row) => row.props.testID);
  expect(order).toEqual(
    ["casual", "auto", "business", "gentle", "blunt"].map((s) => `style-option-${s}`),
  );
  expect(view.getByTestId("style-option-gentle").props.accessibilityState.selected).toBe(true);
  expect(view.getByTestId("style-option-auto").props.accessibilityState.selected).toBe(false);
  expect(view.queryByTestId("style-check-gentle")).not.toBeNull();
  expect(view.queryByTestId("style-check-auto")).toBeNull();
  await fireEvent.press(view.getByTestId("style-option-blunt"));
  expect(onSelect).toHaveBeenCalledWith("blunt");
});

it("draws the automatic style as a speech bubble, the same icon the composer chip uses", () => {
  expect(STYLE_ICON.auto).toBe("chatbox-outline");
});
