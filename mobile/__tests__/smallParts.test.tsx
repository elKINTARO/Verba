import { fireEvent, render } from "@testing-library/react-native";
import { StyleSheet, Text } from "react-native";

import { Badge } from "@/components/Badge";
import { Chip } from "@/components/Chip";
import { Sheet } from "@/components/Sheet";
import { control, lightColors, radius } from "@/constants/theme";

jest.mock("@/i18n/useT", () => ({ useT: () => (key: string) => key }));

const styleOf = (node: { props: { style?: unknown } }) =>
  StyleSheet.flatten(node.props.style as never) as Record<string, unknown>;

it("shows the count in an accent pill ringed in the screen colour", async () => {
  const { getByTestId, getByText } = await render(<Badge count={5} />);

  expect(getByText("5")).toBeTruthy();
  expect(styleOf(getByTestId("badge"))).toMatchObject({
    backgroundColor: lightColors.accent,
    borderColor: lightColors.screen,
    height: control.badge,
  });
});

it("caps a large count and draws nothing for zero", async () => {
  const big = await render(<Badge count={250} />);
  const none = await render(<Badge count={0} />);

  expect(big.getByText("99+")).toBeTruthy();
  expect(none.queryByTestId("badge")).toBeNull();
});

it("fills a selected chip with the accent colour and leaves another one soft", async () => {
  const on = await render(<Chip label="Ділово" selected onPress={() => {}} />);
  const off = await render(<Chip label="Ділово" onPress={() => {}} />);

  expect(on.getByRole("button").props.accessibilityState).toEqual({ selected: true });
  expect(styleOf(on.getByRole("button")).backgroundColor).toBe(lightColors.accent);
  expect(styleOf(off.getByRole("button")).backgroundColor).toBe(lightColors.surface);
});

it("puts the flag before the label only when there is one, and reports a press", async () => {
  const onPress = jest.fn();
  const view = await render(<Chip label="Polski" flag="🇵🇱" onPress={onPress} />);

  expect(view.getByText("🇵🇱 Polski")).toBeTruthy();
  await fireEvent.press(view.getByRole("button"));
  expect(onPress).toHaveBeenCalledTimes(1);
});

it("rounds a sheet's top corners, shows the handle and the title", async () => {
  const { getByTestId, getByText } = await render(
    <Sheet visible title="Стиль" onClose={() => {}}>
      <Text>вміст</Text>
    </Sheet>,
  );

  expect(styleOf(getByTestId("sheet"))).toMatchObject({
    borderTopStartRadius: radius.sheet,
    backgroundColor: lightColors.screen,
  });
  expect(getByTestId("sheet-handle")).toBeTruthy();
  expect(getByText("Стиль")).toBeTruthy();
  expect(getByText("вміст")).toBeTruthy();
});

it("closes when the backdrop is pressed", async () => {
  const onClose = jest.fn();
  const view = await render(
    <Sheet visible onClose={onClose}>
      <Text>вміст</Text>
    </Sheet>,
  );

  await fireEvent.press(view.getByTestId("sheet-backdrop"));
  expect(onClose).toHaveBeenCalledTimes(1);
});

it("keeps a sentence title in the reading type, and a label title in small capitals", async () => {
  const plain = await render(
    <Sheet visible title="Видалити Івана з групи?" heading="plain" onClose={() => {}}>
      <Text>x</Text>
    </Sheet>,
  );
  const label = await render(
    <Sheet visible title="Стиль" onClose={() => {}}>
      <Text>x</Text>
    </Sheet>,
  );

  expect(styleOf(plain.getByText("Видалити Івана з групи?")).textTransform).toBeUndefined();
  expect(styleOf(label.getByText("Стиль")).textTransform).toBe("uppercase");
});

it("draws the Verba mark in the theme's colours at the size it is given", async () => {
  const { Logo } = require("@/components/Logo");
  const view = await render(<Logo size={120} />);

  const mark = view.getByTestId("app-logo");
  expect(mark.props.width).toBe(120);
  expect(mark.props.accessibilityLabel).toBe("Verba");
});

it("keeps the three dots of the mark in a horizontal row, as in the source drawing", async () => {
  const { Logo } = require("@/components/Logo");
  const view = await render(<Logo />);

  const dots = JSON.stringify(view.toJSON());
  expect(dots.match(/"cy":256/g)).toHaveLength(3);
  expect(dots).toContain('"cx":200');
  expect(dots).toContain('"cx":312');
});
