import { hasHardwareKeyboard, shouldSendOnEnter } from "@/components/composerKeys";

const WITH_KEYBOARD = true;
const TOUCH_ONLY = false;

it("sends on a plain Enter at a desk", () => {
  expect(shouldSendOnEnter({ key: "Enter" }, WITH_KEYBOARD)).toBe(true);
});

it("writes a new line on Shift+Enter", () => {
  expect(shouldSendOnEnter({ key: "Enter", shiftKey: true }, WITH_KEYBOARD)).toBe(false);
});

it("ignores every other key", () => {
  for (const key of ["a", " ", "Backspace", "Tab", "ArrowUp", "Escape"]) {
    expect(shouldSendOnEnter({ key }, WITH_KEYBOARD)).toBe(false);
  }
});

it("does not send while an IME is composing", () => {
  expect(shouldSendOnEnter({ key: "Enter", isComposing: true }, WITH_KEYBOARD)).toBe(false);
});

it("leaves Enter as a newline on a touch screen", () => {
  expect(shouldSendOnEnter({ key: "Enter" }, TOUCH_ONLY)).toBe(false);
});

describe("hasHardwareKeyboard", () => {
  const original = window.matchMedia;
  afterEach(() => {
    window.matchMedia = original;
  });

  it("is true for a fine pointer", () => {
    window.matchMedia = ((q: string) => ({ matches: q === "(pointer: fine)" })) as never;
    expect(hasHardwareKeyboard()).toBe(true);
  });

  it("is false for a coarse pointer", () => {
    window.matchMedia = (() => ({ matches: false })) as never;
    expect(hasHardwareKeyboard()).toBe(false);
  });

  it("is false where matchMedia does not exist, rather than throwing", () => {
    window.matchMedia = undefined as never;
    expect(hasHardwareKeyboard()).toBe(false);
  });
});
