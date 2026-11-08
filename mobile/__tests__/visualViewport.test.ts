import { fitToVisualViewport, keepAppInsideVisualViewport } from "@/services/visualViewport";

function fakeViewport(height: number, offsetTop = 0) {
  const listeners: Record<string, (() => void)[]> = {};
  return {
    height,
    offsetTop,
    addEventListener: (type: string, fn: () => void) => {
      (listeners[type] ??= []).push(fn);
    },
    change(next: { height?: number; offsetTop?: number }, event: "resize" | "scroll") {
      if (next.height !== undefined) this.height = next.height;
      if (next.offsetTop !== undefined) this.offsetTop = next.offsetTop;
      for (const fn of listeners[event] ?? []) fn();
    },
    listenerCount: (type: string) => (listeners[type] ?? []).length,
  };
}

const fakeTarget = () => ({
  style: { height: "", transform: "", position: "", top: "", left: "" },
});

it("sizes the app to the visible area straight away, not only after an event", () => {
  const target = fakeTarget();

  fitToVisualViewport(fakeViewport(844), target);

  expect(target.style.height).toBe("844px");
});

it("pins the app instead of only sizing it", () => {
  const target = fakeTarget();

  fitToVisualViewport(fakeViewport(844), target);

  expect(target.style.position).toBe("fixed");
  expect(target.style.top).toBe("0");
});

it("shrinks the app when the keyboard takes half the screen", () => {
  const viewport = fakeViewport(844);
  const target = fakeTarget();
  fitToVisualViewport(viewport, target);

  viewport.change({ height: 380 }, "resize");

  expect(target.style.height).toBe("380px");
});

it("follows Safari's pan so nothing is left above the screen", () => {
  const viewport = fakeViewport(844);
  const target = fakeTarget();
  fitToVisualViewport(viewport, target);

  viewport.change({ height: 380, offsetTop: 120 }, "scroll");

  expect(target.style.transform).toBe("translateY(120px)");
});

it("listens for the pan as well as the resize", () => {
  const viewport = fakeViewport(844);

  fitToVisualViewport(viewport, fakeTarget());

  expect(viewport.listenerCount("resize")).toBe(1);
  expect(viewport.listenerCount("scroll")).toBe(1);
});

it("finds the app's root element and sizes it", () => {
  const viewport = fakeViewport(400);
  const root = fakeTarget();
  const globals = globalThis as Record<string, unknown>;
  globals.visualViewport = viewport;
  globals.document = { getElementById: (id: string) => (id === "root" ? root : null) };

  try {
    keepAppInsideVisualViewport();
    expect(root.style.height).toBe("400px");
  } finally {
    delete globals.visualViewport;
    delete globals.document;
  }
});

it("does nothing at all off a browser, where there is no such viewport", () => {
  expect(() => keepAppInsideVisualViewport()).not.toThrow();
});
