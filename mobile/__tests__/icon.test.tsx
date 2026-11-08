import { render } from "@testing-library/react-native";
import fs from "fs";
import path from "path";
import { processColor, StyleSheet } from "react-native";

import { Icon, paintedNodes } from "@/components/Icon";
import { icons, type IconName } from "@/constants/icons.generated";
import { lightColors } from "@/constants/theme";

const names = Object.keys(icons) as IconName[];

const strokesOf = (name: IconName, ink: string, accent: string) =>
  new Set(paintedNodes(icons[name], ink, accent).map((node) => node.props.stroke));

it.each(names)("draws %s", async (name) => {
  const { getByTestId } = await render(<Icon name={name} />);

  expect(getByTestId(`svg-icon-${name}`)).toBeTruthy();
});

it("paints the two parts of a two-tone icon with the two colours it is given", () => {
  expect(strokesOf("camera-translate", "#111111", "#222222")).toEqual(
    new Set(["#111111", "#222222"]),
  );
});

it("gives a one-colour caller one colour, even on a two-tone icon", () => {
  expect(strokesOf("camera-translate", "#111111", "#111111")).toEqual(new Set(["#111111"]));
});

it("leaves a stroke-only shape unfilled", () => {
  const fills = paintedNodes(icons.info, "#111111", "#111111").map((node) => node.props.fill);

  expect(new Set(fills)).toEqual(new Set(["none"]));
});

it("scales the drawing without changing its proportions", async () => {
  const { getByTestId } = await render(<Icon name="back" size={32} />);

  const svg = getByTestId("svg-icon-back");

  expect(svg.props.width).toBe(32);
  expect(svg.props.height).toBeCloseTo((32 * 16) / 9);
});

it("flips a drawing sideways only when asked to", async () => {
  const flipped = await render(<Icon name="back" mirror />);
  const plain = await render(<Icon name="back" />);

  const styleOf = (view: typeof flipped) =>
    StyleSheet.flatten(view.getByTestId("svg-icon-back").props.style);

  expect(styleOf(flipped).transform).toEqual([{ scaleX: -1 }]);
  expect(styleOf(plain).transform).toBeUndefined();
});

it.each(names)("keeps every shape of the source drawing in %s", (name) => {
  const file = path.join(__dirname, "..", "assets/verba/icons", icons[name].source);
  const drawing = fs.readFileSync(file, "utf8").replace(/<defs>[\s\S]*?<\/defs>/g, "");

  expect(icons[name].nodes).toHaveLength((drawing.match(/<(path|circle|rect)\b/g) ?? []).length);
});

it("keeps the dimming the source group carried", () => {
  expect(icons["chevron-up"].nodes.every((node) => node.props.opacity === 0.55)).toBe(true);
});

it("lets a stroke run to the edge of its box without being cut", async () => {
  const { getByTestId } = await render(<Icon name="search" />);

  expect(StyleSheet.flatten(getByTestId("svg-icon-search").props.style).overflow).toBe("visible");
});

it("takes the ink from the theme's text colour when no colour is given", async () => {
  const view = await render(<Icon name="info" />);

  const strokes: unknown[] = [];
  const walk = (node: unknown) => {
    if (!node || typeof node !== "object") return;
    const { props, children } = node as { props?: Record<string, unknown>; children?: unknown[] };
    const stroke = props?.stroke as { payload?: unknown } | undefined;
    if (stroke && typeof stroke === "object") strokes.push(stroke.payload);
    (Array.isArray(children) ? children : []).forEach(walk);
  };
  [view.toJSON()].flat().forEach(walk);

  expect(strokes.length).toBeGreaterThan(0);
  expect(new Set(strokes)).toEqual(new Set([processColor(lightColors.text)]));
});

it("keeps every colour out of the generated file, so a theme can recolour every icon", () => {
  const source = fs.readFileSync(path.join(__dirname, "..", "constants/icons.generated.ts"), "utf8");

  expect(source.match(/#[0-9a-fA-F]{3,8}\b/g)).toBeNull();
});
