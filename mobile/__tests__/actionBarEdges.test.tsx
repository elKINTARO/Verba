import { render } from "@testing-library/react-native";
import { StyleSheet } from "react-native";
import React from "react";

let mockInsets = { top: 0, bottom: 0, left: 0, right: 0 };

jest.mock("react-native-safe-area-context", () => ({
  useSafeAreaInsets: () => mockInsets,
}));

jest.mock("react-native/Libraries/Utilities/useWindowDimensions", () => ({
  __esModule: true,
  default: () => ({ width: 390, height: 844, scale: 3, fontScale: 1 }),
}));

import { MessageActions, type BubbleRect } from "@/components/MessageActions";
import { bubble } from "@/constants/theme";

const NOTCHED = { top: 59, bottom: 34, left: 0, right: 0 };
const FLAT = { top: 0, bottom: 0, left: 0, right: 0 };

const EMOJI_BAR_HEIGHT = 48;
const ICON_BAR_HEIGHT = 46;

async function openOn(rect: BubbleRect) {
  const view = await render(
    <MessageActions
      visible
      rect={rect}
      chosen={null}
      onReact={jest.fn()}
      onClose={jest.fn()}
      actions={[{ key: "reply", icon: "arrow-undo-outline", label: "Відповісти", onPress: jest.fn() }]}
    />,
  );
  const top = (id: string) =>
    (StyleSheet.flatten(view.getByTestId(id).props.style as never) as { top: number }).top;
  return { emoji: top("reaction-bar"), icons: top("message-action-bar") };
}

beforeEach(() => {
  mockInsets = FLAT;
});

describe("where the bars land at the edges of a notched screen", () => {
  it("keeps the emoji row clear of the notch, not merely on screen", async () => {
    mockInsets = NOTCHED;

    const { emoji } = await openOn({ x: 20, y: 70, width: 200, height: 40 });

    expect(emoji).toBeGreaterThanOrEqual(NOTCHED.top);
  });

  it("keeps the icon row clear of the home indicator", async () => {
    mockInsets = NOTCHED;

    const { icons } = await openOn({ x: 20, y: 760, width: 200, height: 40 });

    expect(icons + ICON_BAR_HEIGHT).toBeLessThanOrEqual(844 - NOTCHED.bottom);
  });

  it("still hugs the edges on a flat screen, where nothing is in the way", async () => {
    const { emoji, icons } = await openOn({ x: 20, y: 0, width: 200, height: 844 });

    expect(emoji).toBeLessThan(NOTCHED.top);
    expect(icons + ICON_BAR_HEIGHT).toBeGreaterThan(844 - NOTCHED.bottom);
  });

  it("leaves a bubble in the middle alone — the clamps are for the edges only", async () => {
    mockInsets = NOTCHED;

    const { emoji, icons } = await openOn({ x: 20, y: 400, width: 200, height: 40 });

    expect(emoji).toBe(400 - 10 - EMOJI_BAR_HEIGHT);
    expect(icons).toBe(400 + 40 + 10);
  });
});

describe("the lit-up bubble keeps its own rounded shape", () => {
  const rect = { x: 40, y: 300, width: 200, height: 60 };

  async function cornersOf(own: boolean) {
    const view = await render(
      <MessageActions
        visible
        rect={rect}
        own={own}
        chosen={null}
        onReact={jest.fn()}
        onClose={jest.fn()}
        actions={[]}
      />,
    );
    const flat = (node: { props: Record<string, unknown> }) =>
      StyleSheet.flatten(node.props.style as never) as Record<string, number>;
    return (key: string) => {
      const patch = view.getByTestId(`actions-corner-${key}`);
      const ring = flat(patch.children[0] as never);
      const box = flat(patch);
      const inner = ring.borderRadius - ring.borderWidth;
      return {
        box,
        inner,
        centre: { x: box.start + ring.start + ring.borderRadius, y: box.top + ring.top + ring.borderRadius },
        reachesFarCorner: ring.borderRadius >= Math.SQRT2 * box.width,
      };
    };
  }

  it("dims only what lies outside each rounded corner, tucked inside the bubble's box", async () => {
    const corner = await cornersOf(false);
    const topLeft = corner("top-left");
    const topRight = corner("top-right");

    expect(topLeft.box).toMatchObject({ start: rect.x, top: rect.y, width: bubble.radius });
    expect(topLeft.centre).toEqual({ x: rect.x + bubble.radius, y: rect.y + bubble.radius });
    expect(topRight.box.start + topRight.box.width).toBe(rect.x + rect.width);
    expect(topRight.centre).toEqual({ x: rect.x + rect.width - bubble.radius, y: rect.y + bubble.radius });
    for (const key of ["top-left", "top-right", "bottom-left", "bottom-right"]) {
      const c = corner(key);
      expect(c.inner).toBe(c.box.width);
      expect(c.reachesFarCorner).toBe(true);
    }
  });

  it("puts the tail on the left for someone else's message", async () => {
    const corner = await cornersOf(false);

    expect(corner("bottom-left").box.width).toBe(bubble.tail);
    expect(corner("bottom-right").box.width).toBe(bubble.radius);
    expect(corner("bottom-left").centre).toEqual({
      x: rect.x + bubble.tail,
      y: rect.y + rect.height - bubble.tail,
    });
  });

  it("and on the right for your own", async () => {
    const corner = await cornersOf(true);

    expect(corner("bottom-right").box.width).toBe(bubble.tail);
    expect(corner("bottom-left").box.width).toBe(bubble.radius);
    expect(corner("bottom-right").centre).toEqual({
      x: rect.x + rect.width - bubble.tail,
      y: rect.y + rect.height - bubble.tail,
    });
  });
});
