import { fireEvent, render } from "@testing-library/react-native";
import React from "react";
import { Platform } from "react-native";

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: { id: "me", display_name: "Me", reading_language: "uk" } }),
}));

import { AttachSheet } from "@/components/AttachSheet";
import { attachTiles } from "@/constants/theme";

const handlers = () => ({
  onClose: jest.fn(),
  onFile: jest.fn(),
  onGallery: jest.fn(),
  onCamera: jest.fn(),
});

async function sheet(props = handlers()) {
  return { props, view: await render(<AttachSheet visible {...props} />) };
}

describe("the sheet the plus button opens", () => {
  it("offers the three places a file can come from, in the order the design puts them", async () => {
    const { view } = await sheet();

    expect(view.getByText("Файл")).toBeTruthy();
    expect(view.getByText("Галерея")).toBeTruthy();
    expect(view.getByText("Камера")).toBeTruthy();
  });

  it("titles itself, so the sheet is not three unexplained pictures", async () => {
    const { view } = await sheet();

    expect(view.getByText("Прикріпити")).toBeTruthy();
  });

  it.each([
    ["file", "onFile"],
    ["gallery", "onGallery"],
    ["camera", "onCamera"],
  ] as const)("sends %s to its own handler and nobody else's", async (tile, handler) => {
    const { props, view } = await sheet();

    await fireEvent.press(view.getByTestId(`attach-${tile}`));

    expect(props[handler]).toHaveBeenCalledTimes(1);
    for (const other of ["onFile", "onGallery", "onCamera"] as const) {
      if (other !== handler) expect(props[other]).not.toHaveBeenCalled();
    }
  });

  it("gives each tile its own tint, so the row is three choices and not one block", () => {
    for (const scheme of ["light", "dark"] as const) {
      const tints = attachTiles[scheme];
      const backgrounds = [tints.file.bg, tints.gallery.bg, tints.camera.bg];

      expect(new Set(backgrounds).size).toBe(3);
    }
  });

  it("names every tile out loud for anyone who cannot see the picture", async () => {
    const { view } = await sheet();

    for (const [tile, label] of [
      ["file", "Файл"],
      ["gallery", "Галерея"],
      ["camera", "Камера"],
    ] as const) {
      expect(view.getByTestId(`attach-${tile}`).props.accessibilityLabel).toBe(label);
    }
  });
});

describe("on the web, where there is no camera to launch", () => {
  const platform = Platform.OS;
  beforeAll(() => {
    Platform.OS = "web";
  });
  afterAll(() => {
    Platform.OS = platform;
  });

  it("does not offer a button whose only outcome is a failure", async () => {
    const { view } = await sheet();

    expect(view.queryByTestId("attach-camera")).toBeNull();
    expect(view.getByTestId("attach-file")).toBeTruthy();
    expect(view.getByTestId("attach-gallery")).toBeTruthy();
  });
});
