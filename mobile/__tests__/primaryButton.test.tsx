import { fireEvent, render } from "@testing-library/react-native";
import { StyleSheet } from "react-native";

import { PrimaryButton } from "@/components/PrimaryButton";
import { control, lightColors, radius } from "@/constants/theme";

async function renderButton(props: Partial<React.ComponentProps<typeof PrimaryButton>> = {}) {
  const onPress = jest.fn();
  const view = await render(<PrimaryButton title="Далі" onPress={onPress} {...props} />);
  const button = view.getByRole("button");
  return { ...view, button, onPress, style: StyleSheet.flatten(button.props.style) };
}

it("shows its title and answers a press", async () => {
  const { getByText, button, onPress } = await renderButton();

  expect(getByText("Далі")).toBeTruthy();
  fireEvent.press(button);

  expect(onPress).toHaveBeenCalledTimes(1);
});

it("is a pill as tall as the mockup's button", async () => {
  const { style } = await renderButton();

  expect(style.minHeight).toBe(control.button);
  expect(style.borderRadius).toBe(radius.button);
});

describe("variants", () => {
  it("fills the primary button with the accent", async () => {
    const { style, getByText } = await renderButton();

    expect(style.backgroundColor).toBe(lightColors.accent);
    expect(StyleSheet.flatten(getByText("Далі").props.style).color).toBe(lightColors.onAccent);
  });

  it("makes the secondary button a quiet field", async () => {
    const { style, getByText } = await renderButton({ variant: "secondary" });

    expect(style.backgroundColor).toBe(lightColors.field);
    expect(StyleSheet.flatten(getByText("Далі").props.style).color).toBe(lightColors.text);
  });

  it("makes the danger button red with white text", async () => {
    const { style, getByText } = await renderButton({ variant: "danger" });

    expect(style.backgroundColor).toBe(lightColors.dangerFill);
    expect(StyleSheet.flatten(getByText("Далі").props.style).color).toBe(lightColors.onDanger);
  });
});

describe("when it cannot be pressed", () => {
  it("goes flat sand with quiet text and ignores a press while disabled", async () => {
    const { style, button, onPress, getByText } = await renderButton({ disabled: true });

    fireEvent.press(button);

    expect(style.backgroundColor).toBe(lightColors.field);
    expect(StyleSheet.flatten(getByText("Далі").props.style).color).toBe(lightColors.textSecondary);
    expect(onPress).not.toHaveBeenCalled();
    expect(button.props.accessibilityState).toMatchObject({ disabled: true });
  });

  it("swaps the title for a spinner and ignores a press while loading", async () => {
    const { queryByText, button, onPress } = await renderButton({ loading: true });

    fireEvent.press(button);

    expect(queryByText("Далі")).toBeNull();
    expect(onPress).not.toHaveBeenCalled();
    expect(button.props.accessibilityState).toMatchObject({ busy: true });
  });
});
