type VisualViewport = {
  height: number;
  offsetTop: number;
  addEventListener: (type: string, listener: () => void) => void;
};

type Fittable = {
  style: { height: string; transform: string; position: string; top: string; left: string };
};

export function fitToVisualViewport(viewport: VisualViewport, target: Fittable): void {
  target.style.position = "fixed";
  target.style.top = "0";
  target.style.left = "0";

  const apply = () => {
    target.style.height = `${viewport.height}px`;
    target.style.transform = `translateY(${viewport.offsetTop}px)`;
  };
  viewport.addEventListener("resize", apply);
  viewport.addEventListener("scroll", apply);
  apply();
}

export function keepAppInsideVisualViewport(): void {
  const viewport = (globalThis as { visualViewport?: VisualViewport }).visualViewport;
  const target = globalThis.document?.getElementById("root");
  if (!viewport || !target) return;

  target.style.width = "100%";
  fitToVisualViewport(viewport, target);
}
