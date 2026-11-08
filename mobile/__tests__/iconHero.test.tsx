import { render } from "@testing-library/react-native";
import { StyleSheet } from "react-native";

import { IconHero } from "@/components/IconHero";
import { font, lightColors, radius, tile, type } from "@/constants/theme";

const styleOf = (node: { props: { style?: unknown } }) =>
  StyleSheet.flatten(node.props.style as never) as Record<string, unknown>;

it("shows the icon, the title and the line under it", async () => {
  const { getByTestId, getByText } = await render(
    <IconHero icon="lock" title="Код із SMS" subtitle="Надіслали на ваш номер." />,
  );

  expect(getByTestId("svg-icon-lock")).toBeTruthy();
  expect(getByText("Код із SMS")).toBeTruthy();
  expect(getByText("Надіслали на ваш номер.")).toBeTruthy();
});

it("shows no empty line when there is no subtitle", async () => {
  const { queryByTestId } = await render(<IconHero icon="lock" title="Код із SMS" />);

  expect(queryByTestId("icon-hero-subtitle")).toBeNull();
});

it("sets the icon on a soft rounded tile the size of the mockup's", async () => {
  const { getByTestId } = await render(<IconHero icon="lock" title="Код із SMS" />);

  expect(styleOf(getByTestId("icon-hero-tile"))).toMatchObject({
    width: tile.hero,
    height: tile.hero,
    borderRadius: radius.hero,
    backgroundColor: lightColors.accentSoft,
  });
});

it("turns the tile red for a screen that warns", async () => {
  const { getByTestId } = await render(<IconHero icon="trash" title="Видалити?" tone="danger" />);

  expect(styleOf(getByTestId("icon-hero-tile")).backgroundColor).toBe(lightColors.dangerSoft);
});

it("centres a heavy title over a quieter subtitle", async () => {
  const { getByText } = await render(
    <IconHero icon="lock" title="Код із SMS" subtitle="Надіслали на ваш номер." />,
  );

  expect(styleOf(getByText("Код із SMS"))).toMatchObject({
    fontSize: type.entry,
    fontFamily: font.extraBold,
    textAlign: "center",
    color: lightColors.text,
  });
  expect(styleOf(getByText("Надіслали на ваш номер."))).toMatchObject({
    fontSize: type.small,
    textAlign: "center",
    color: lightColors.textSecondary,
  });
});

it("tells a screen reader the title is a heading", async () => {
  const { getByText } = await render(<IconHero icon="lock" title="Код із SMS" />);

  expect(getByText("Код із SMS").props.accessibilityRole).toBe("header");
});
