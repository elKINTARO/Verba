import { render } from "@testing-library/react-native";
import { StyleSheet } from "react-native";

import { Avatar } from "@/components/Avatar";
import { AVATAR_PRESETS } from "@/constants/avatarPresets";
import { control, lightColors } from "@/constants/theme";

const styleOf = (node: { props: { style?: unknown } }) =>
  StyleSheet.flatten(node.props.style as never) as Record<string, unknown>;

it("ships fourteen illustrated presets", () => {
  expect(AVATAR_PRESETS).toHaveLength(14);
});

it("draws the chosen preset instead of the initials", async () => {
  const view = await render(<Avatar name="Олена" preset={3} />);

  expect(view.getByTestId("avatar-picture").props.source).toBe(AVATAR_PRESETS[2]);
  expect(view.queryByText("О")).toBeNull();
});

it("falls back to the initials when there is no preset or it is out of range", async () => {
  const none = await render(<Avatar name="Олена" />);
  const wild = await render(<Avatar name="Олена" preset={99} />);

  expect(none.getByText("О")).toBeTruthy();
  expect(wild.getByText("О")).toBeTruthy();
});

it("rings the avatar in the accent colour only when asked", async () => {
  const ringed = await render(<Avatar name="Олена" ring />);
  const plain = await render(<Avatar name="Олена" />);

  expect(styleOf(ringed.getByTestId("avatar-circle"))).toMatchObject({
    borderWidth: 2,
    borderColor: lightColors.accent,
  });
  expect(styleOf(plain.getByTestId("avatar-circle")).borderWidth).toBeUndefined();
});

it("shows the presence dot at the mockup's size, with an outline in the screen colour", async () => {
  const on = await render(<Avatar name="Олена" presence />);
  const off = await render(<Avatar name="Олена" />);

  expect(styleOf(on.getByTestId("avatar-presence"))).toMatchObject({
    width: control.dot,
    borderColor: lightColors.screen,
  });
  expect(off.queryByTestId("avatar-presence")).toBeNull();
});

it("shrinks the picture by the ring so the ring stays visible", async () => {
  const view = await render(<Avatar name="Олена" preset={3} ring size={64} />);

  expect(styleOf(view.getByTestId("avatar-picture")).width).toBe(60);
});

it("moves the presence dot to the top when the group mark holds the bottom corner", async () => {
  const view = await render(<Avatar name="Реліз" group presence />);

  expect(styleOf(view.getByTestId("avatar-presence"))).toMatchObject({ top: 0 });
});
