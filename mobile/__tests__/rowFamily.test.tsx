import { fireEvent, render } from "@testing-library/react-native";
import { StyleSheet } from "react-native";

import { CheckRow } from "@/components/CheckRow";
import { RadioRow } from "@/components/RadioRow";
import { SettingsGroup } from "@/components/SettingsGroup";
import { SettingsRow } from "@/components/SettingsRow";
import { ToggleRow } from "@/components/ToggleRow";
import { control, lightColors, radius, tile, toggle } from "@/constants/theme";

const styleOf = (node: { props: { style?: unknown } }) =>
  StyleSheet.flatten(node.props.style as never) as Record<string, unknown>;

it("puts a divider between rows and none before the first or after the last", async () => {
  const { queryAllByTestId } = await render(
    <SettingsGroup>
      <SettingsRow label="A" onPress={() => {}} />
      <SettingsRow label="B" onPress={() => {}} />
      <SettingsRow label="C" onPress={() => {}} />
    </SettingsGroup>,
  );

  expect(queryAllByTestId("settings-divider")).toHaveLength(2);
});

it("rounds the group like a card on the surface colour", async () => {
  const { getByTestId } = await render(
    <SettingsGroup>
      <SettingsRow label="A" onPress={() => {}} />
    </SettingsGroup>,
  );

  expect(styleOf(getByTestId("settings-group"))).toMatchObject({
    backgroundColor: lightColors.surface,
    borderRadius: radius.card,
  });
});

it("shows label, hint and value, and answers a press as a button", async () => {
  const onPress = jest.fn();
  const { getByText, getByRole } = await render(
    <SettingsRow icon="bell" label="Сповіщення" hint="Звук" value="Увімкнено" onPress={onPress} />,
  );

  expect(getByText("Звук")).toBeTruthy();
  expect(getByText("Увімкнено")).toBeTruthy();
  await fireEvent.press(getByRole("button"));
  expect(onPress).toHaveBeenCalledTimes(1);
});

it("sets the icon on a soft tile and turns it red for a dangerous action", async () => {
  const plain = await render(<SettingsRow icon="trash" label="X" onPress={() => {}} />);
  const danger = await render(<SettingsRow icon="trash" label="X" tone="danger" onPress={() => {}} />);

  expect(styleOf(plain.getByTestId("settings-row-tile"))).toMatchObject({
    width: tile.row,
    borderRadius: radius.tile,
    backgroundColor: lightColors.accentSoft,
  });
  expect(styleOf(danger.getByTestId("settings-row-tile")).backgroundColor).toBe(lightColors.dangerSoft);
  expect(styleOf(danger.getByText("X")).color).toBe(lightColors.danger);
});

it("leaves no tile when a row has no icon", async () => {
  const { queryByTestId } = await render(<SettingsRow label="X" onPress={() => {}} />);

  expect(queryByTestId("settings-row-tile")).toBeNull();
});

it("marks the chosen radio as selected and fills its dot", async () => {
  const on = await render(<RadioRow label="Українська" selected onPress={() => {}} />);
  const off = await render(<RadioRow label="English" selected={false} onPress={() => {}} />);

  expect(on.getByRole("radio").props.accessibilityState).toEqual({ selected: true });
  expect(on.getByTestId("radio-dot")).toBeTruthy();
  expect(styleOf(on.getByTestId("radio-ring")).borderColor).toBe(lightColors.accent);
  expect(off.queryByTestId("radio-dot")).toBeNull();
  expect(styleOf(off.getByTestId("radio-ring")).borderColor).toBe(lightColors.ring);
});

it("makes a checked box a rounded accent square and an unchecked one an empty outline", async () => {
  const on = await render(<CheckRow label="A" checked onPress={() => {}} />);
  const off = await render(<CheckRow label="B" checked={false} onPress={() => {}} />);

  expect(on.getByRole("checkbox").props.accessibilityState).toEqual({ checked: true });
  expect(styleOf(on.getByTestId("check-box"))).toMatchObject({
    borderRadius: radius.check,
    width: control.mark,
    backgroundColor: lightColors.accent,
  });
  expect(styleOf(off.getByTestId("check-box")).backgroundColor).toBeUndefined();
});

it("reports a press on a radio and a check row", async () => {
  const radio = jest.fn();
  const check = jest.fn();
  const view = await render(
    <>
      <RadioRow label="R" selected={false} onPress={radio} />
      <CheckRow label="C" checked={false} onPress={check} />
    </>,
  );

  await fireEvent.press(view.getByRole("radio"));
  await fireEvent.press(view.getByRole("checkbox"));
  expect(radio).toHaveBeenCalledTimes(1);
  expect(check).toHaveBeenCalledTimes(1);
});

it("shows a switched-on row with the green track and the knob at the end", async () => {
  const on = await render(<ToggleRow label="Переклад" value onValueChange={() => {}} />);
  const off = await render(<ToggleRow label="Переклад" value={false} onValueChange={() => {}} />);

  expect(on.getByRole("switch").props.accessibilityState).toEqual({ checked: true });
  expect(styleOf(on.getByTestId("toggle-track"))).toMatchObject({
    backgroundColor: lightColors.switchOn,
    width: toggle.width,
    alignItems: "flex-end",
  });
  expect(styleOf(off.getByTestId("toggle-track"))).toMatchObject({
    backgroundColor: lightColors.switchOff,
    alignItems: "flex-start",
  });
});

it("hands the opposite value to its owner when pressed", async () => {
  const onValueChange = jest.fn();
  const view = await render(<ToggleRow label="Переклад" value onValueChange={onValueChange} />);

  await fireEvent.press(view.getByRole("switch"));

  expect(onValueChange).toHaveBeenCalledWith(false);
});
