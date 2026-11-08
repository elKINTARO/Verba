import { act, fireEvent, render } from "@testing-library/react-native";
import React from "react";

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: { id: "me", display_name: "Me", reading_language: "uk" } }),
}));

jest.mock("@/services/token", () => ({ getToken: async () => "jwt-token" }));

jest.mock("@/services/config", () => ({
  API_URL: "https://verba.test/api",
  API_BASE_URL: "https://verba.test",
  SAME_ORIGIN_API: false,
  apiConfigError: null,
}));

const mockShare = jest.fn(async (_attachment: unknown) => {});
const mockBack = jest.fn();
let mockParams: Record<string, string> = { id: "att-photo" };

jest.mock("@/services/attachments", () => ({
  ...jest.requireActual("@/services/attachments"),
  shareAttachment: (attachment: unknown) => mockShare(attachment),
}));

jest.mock("expo-router", () => ({
  Stack: { Screen: () => null },
  useLocalSearchParams: () => mockParams,
  useRouter: () => ({ back: mockBack, canGoBack: () => true, replace: jest.fn(), push: jest.fn() }),
}));

jest.mock("react-native-safe-area-context", () => ({
  useSafeAreaInsets: () => ({ top: 47, bottom: 34, left: 0, right: 0 }),
}));

import AttachmentScreen from "@/app/attachment/[id]";

function open() {
  return render(<AttachmentScreen />);
}

beforeEach(() => {
  jest.clearAllMocks();
  mockParams = { id: "att-photo", name: "IMG_0042.jpg", type: "image/jpeg" };
});

it("shows the picture itself, whole and not cropped", async () => {
  const view = await open();

  const image = view.getByTestId("full-image");
  expect(image.props.resizeMode).toBe("contain");
  expect(image.props.source).toEqual({
    uri: "https://verba.test/api/attachments/att-photo",
    headers: { Authorization: "Bearer jwt-token" },
  });
});

it("closes on a tap anywhere the picture is", async () => {
  const view = await open();

  await fireEvent.press(view.getByTestId("full-image").parent!);

  expect(mockBack).toHaveBeenCalled();
});

it("lets the fingers spread the picture to read the small print", async () => {
  const view = await open();

  const stage = view.getByTestId("image-zoom");
  expect(stage.props.maximumZoomScale).toBeGreaterThanOrEqual(3);
  expect(stage.props.minimumZoomScale).toBe(1);
});

it("does not close on a tap while the picture is zoomed in, only once it is back", async () => {
  const view = await open();
  const zoomTo = (zoomScale: number) =>
    act(async () =>
      fireEvent.scroll(view.getByTestId("image-zoom"), { nativeEvent: { zoomScale } }),
    );

  await zoomTo(2.5);
  await fireEvent.press(view.getByTestId("full-image").parent!);
  expect(mockBack).not.toHaveBeenCalled();

  await zoomTo(1);
  await fireEvent.press(view.getByTestId("full-image").parent!);
  expect(mockBack).toHaveBeenCalled();
});

it("closes from the cross as well", async () => {
  const view = await open();

  await fireEvent.press(view.getByTestId("close-attachment"));

  expect(mockBack).toHaveBeenCalled();
});

it("hands the file to the system with the name and type it was sent under", async () => {
  const view = await open();

  await fireEvent.press(view.getByTestId("share-attachment"));

  expect(mockShare).toHaveBeenCalledWith({
    id: "att-photo",
    file_name: "IMG_0042.jpg",
    content_type: "image/jpeg",
  });
});

it("says so rather than showing black when the picture will not load", async () => {
  const view = await open();

  await act(async () => view.getByTestId("full-image").props.onError());

  expect(view.getByText("Не вдалося показати фото")).toBeTruthy();
  expect(view.queryByTestId("full-image")).toBeNull();
});

it("does not start a second share while the first is still going", async () => {
  let finish!: () => void;
  mockShare.mockReturnValue(new Promise<void>((resolve) => (finish = resolve)));
  const view = await open();

  await fireEvent.press(view.getByTestId("share-attachment"));
  await fireEvent.press(view.getByTestId("share-attachment"));

  expect(mockShare).toHaveBeenCalledTimes(1);
  await act(async () => finish());
});

it("survives a share the system refused, instead of leaving the button dead", async () => {
  const warn = jest.spyOn(console, "warn").mockImplementation(() => {});
  mockShare.mockRejectedValueOnce(new Error("no sheet here"));
  const view = await open();

  await fireEvent.press(view.getByTestId("share-attachment"));
  mockShare.mockResolvedValue(undefined);
  await fireEvent.press(view.getByTestId("share-attachment"));

  expect(mockShare).toHaveBeenCalledTimes(2);
  warn.mockRestore();
});

it("says the share did not go through, and clears that on the next try", async () => {
  const warn = jest.spyOn(console, "warn").mockImplementation(() => {});
  mockShare.mockRejectedValueOnce(new Error("no sheet here"));
  const view = await open();

  await fireEvent.press(view.getByTestId("share-attachment"));
  expect(view.getByText("Не вдалося виконати. Спробуйте ще раз")).toBeTruthy();

  mockShare.mockResolvedValue(undefined);
  await fireEvent.press(view.getByTestId("share-attachment"));
  expect(view.queryByTestId("share-failed")).toBeNull();
  warn.mockRestore();
});
