import { darkColors, lightColors, type ThemeColors } from "@/constants/theme";

function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5]
    .map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

const TEXT_PAIRS: [keyof ThemeColors, keyof ThemeColors][] = [
  ["text", "screen"],
  ["text", "surface"],
  ["textSecondary", "screen"],
  ["textSecondary", "surface"],
  ["onAccent", "accent"],
];

describe.each([
  ["light", lightColors],
  ["dark", darkColors],
])("%s palette", (_name, colors) => {
  it.each(TEXT_PAIRS)("reads %s on %s", (fg, bg) => {
    expect(contrast(colors[fg], colors[bg])).toBeGreaterThanOrEqual(4.5);
  });

  it("keeps white-on-red above the floor the mockup allows", () => {
    expect(contrast(colors.onDanger, colors.dangerFill)).toBeGreaterThanOrEqual(4);
  });
});

it("gives both themes the same set of roles", () => {
  expect(Object.keys(darkColors).sort()).toEqual(Object.keys(lightColors).sort());
});
