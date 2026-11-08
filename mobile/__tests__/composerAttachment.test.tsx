import { act, fireEvent, render, waitFor } from "@testing-library/react-native";
import React from "react";

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: { id: "me", display_name: "Me", reading_language: "uk" } }),
}));

const mockPickPhoto = jest.fn();
const mockPickDocument = jest.fn();
const mockPickCamera = jest.fn();
const mockUpload = jest.fn();

jest.mock("@/services/attachments", () => ({
  pickPhoto: (...args: unknown[]) => mockPickPhoto(...args),
  pickDocument: (...args: unknown[]) => mockPickDocument(...args),
  pickCamera: (...args: unknown[]) => mockPickCamera(...args),
  uploadAttachment: (...args: unknown[]) => mockUpload(...args),
  UnsupportedImageError: class extends Error {},
  CameraDeniedError: class extends Error {},
}));

import { Composer } from "@/components/Composer";
import { ApiError } from "@/services/api";
import { CameraDeniedError, UnsupportedImageError } from "@/services/attachments";

const PHOTO = { uri: "file:///tmp/out.jpg", name: "IMG_0042.jpg", mimeType: "image/jpeg" };
const DOC = { uri: "file:///tmp/plan.pdf", name: "План.pdf", mimeType: "application/pdf" };
const SHOT = { uri: "file:///tmp/shot.jpg", name: "shot.jpg", mimeType: "image/jpeg" };

type Held = {
  aborted: boolean;
  progress: (fraction: number) => Promise<void>;
  finish: (id?: string) => Promise<void>;
};

function heldUploads(): Held[] {
  const held: Held[] = [];
  mockUpload.mockImplementation((_file, { onProgress, signal } = {}) => {
    let settle!: (result: { id: string }) => void;
    const entry: Held = {
      aborted: false,
      progress: (fraction) => act(async () => onProgress(fraction)),
      finish: (id = "att-1") => act(async () => settle({ id })),
    };
    signal?.addEventListener("abort", () => {
      entry.aborted = true;
    });
    held.push(entry);
    return new Promise((resolve) => {
      settle = resolve;
    });
  });
  return held;
}

function renderComposer(props: Partial<React.ComponentProps<typeof Composer>> = {}) {
  return render(
    <Composer onSend={jest.fn(() => true)} onTyping={jest.fn()} bottomInset={0} {...props} />,
  );
}

async function pick(
  view: Awaited<ReturnType<typeof render>>,
  tile: "gallery" | "file" | "camera",
) {
  await fireEvent.press(view.getByTestId("attach-button"));
  await fireEvent.press(view.getByTestId(`attach-${tile}`));
}

let warn: jest.SpyInstance;

beforeEach(() => {
  jest.clearAllMocks();
  warn = jest.spyOn(console, "warn").mockImplementation(() => {});
  mockPickPhoto.mockResolvedValue(PHOTO);
  mockPickDocument.mockResolvedValue(DOC);
  mockPickCamera.mockResolvedValue(SHOT);
  mockUpload.mockResolvedValue({ id: "att-1", kind: "image" });
});

afterEach(() => warn.mockRestore());

describe("attaching from the composer", () => {
  it("offers a file, the gallery and the camera, and nothing else", async () => {
    const view = await renderComposer();

    await fireEvent.press(view.getByTestId("attach-button"));

    expect(view.getByText("Файл")).toBeTruthy();
    expect(view.getByText("Галерея")).toBeTruthy();
    expect(view.getByText("Камера")).toBeTruthy();
  });

  it("takes a photo with the camera rather than opening the gallery", async () => {
    const view = await renderComposer();

    await pick(view, "camera");

    await waitFor(() => expect(view.getByText("shot.jpg")).toBeTruthy());
    expect(mockPickCamera).toHaveBeenCalledTimes(1);
    expect(mockPickPhoto).not.toHaveBeenCalled();
  });

  it("uploads what the camera returned, not what the gallery would have", async () => {
    const onSend = jest.fn(() => true);
    const view = await renderComposer({ onSend });

    await pick(view, "camera");
    await waitFor(() => expect(view.getByTestId("attachment-draft")).toBeTruthy());

    expect(mockUpload.mock.calls[0][0]).toEqual(SHOT);
  });

  it("says so when the camera was refused, like any other picker", async () => {
    mockPickCamera.mockRejectedValue(new Error("camera permission denied"));
    const view = await renderComposer();

    await pick(view, "camera");

    await waitFor(() => expect(view.getByTestId("attach-error")).toBeTruthy());
    expect(view.queryByTestId("attachment-draft")).toBeNull();
  });

  it("keeps the sheet up until the picker has answered, so iOS has a screen to show it from", async () => {
    let answer!: (file: typeof PHOTO) => void;
    mockPickPhoto.mockReturnValue(new Promise((resolve) => (answer = resolve)));
    const view = await renderComposer();

    await pick(view, "gallery");
    expect(view.getByTestId("attach-gallery")).toBeTruthy();

    await act(async () => answer(PHOTO));
    expect(view.queryByTestId("attach-gallery")).toBeNull();
  });

  it("opens one picker for a double tap, not a second that knocks the first away", async () => {
    let answer!: (file: typeof PHOTO) => void;
    mockPickPhoto.mockReturnValue(new Promise((resolve) => (answer = resolve)));
    const view = await renderComposer();

    await pick(view, "gallery");
    await fireEvent.press(view.getByTestId("attach-gallery"));
    await act(async () => answer(PHOTO));

    expect(mockPickPhoto).toHaveBeenCalledTimes(1);
    await waitFor(() => expect(view.getByTestId("attachment-draft")).toBeTruthy());
  });

  it("points at the phone's settings when the camera was not allowed", async () => {
    mockPickCamera.mockRejectedValue(new CameraDeniedError("denied"));
    const view = await renderComposer();

    await pick(view, "camera");

    await waitFor(() =>
      expect(
        view.getByText("Немає доступу до камери. Дозвольте його в Налаштуваннях телефона"),
      ).toBeTruthy(),
    );
    expect(view.queryByTestId("attach-camera")).toBeNull();
  });

  it("shows what was chosen while it is still going up", async () => {
    const uploads = heldUploads();
    const view = await renderComposer();

    await pick(view, "gallery");

    await waitFor(() => expect(view.getByTestId("attachment-draft")).toBeTruthy());
    expect(view.getByText("IMG_0042.jpg")).toBeTruthy();
    expect(view.getByText("Завантаження…")).toBeTruthy();

    await uploads[0].progress(0.5);
    expect(view.getByTestId("attachment-progress").props.style).toEqual(
      expect.arrayContaining([expect.objectContaining({ width: "50%" })]),
    );
  });

  it("will not send a file that has not arrived yet", async () => {
    const uploads = heldUploads();
    const onSend = jest.fn(() => true);
    const view = await renderComposer({ onSend });

    await pick(view, "gallery");
    await waitFor(() => expect(view.getByTestId("attachment-draft")).toBeTruthy());
    await fireEvent.press(view.getByTestId("send-button"));

    expect(onSend).not.toHaveBeenCalled();

    await uploads[0].finish("att-9");
    expect(view.queryByText("Завантаження…")).toBeNull();
    await fireEvent.press(view.getByTestId("send-button"));

    expect(onSend).toHaveBeenCalledWith("", expect.objectContaining({ id: "att-9" }));
  });

  it("sends a caption with the file when there is one", async () => {
    const onSend = jest.fn(() => true);
    const view = await renderComposer({ onSend });

    await pick(view, "file");
    await waitFor(() => expect(view.getByText("План.pdf")).toBeTruthy());
    await fireEvent.changeText(view.getByPlaceholderText("Повідомлення"), "  ось план  ");
    await fireEvent.press(view.getByTestId("send-button"));

    expect(onSend).toHaveBeenCalledWith("ось план", expect.objectContaining({ id: "att-1" }));
  });

  it("clears the draft and the file once the message left", async () => {
    const view = await renderComposer({ onSend: jest.fn(() => true) });

    await pick(view, "gallery");
    await waitFor(() => expect(view.getByTestId("attachment-draft")).toBeTruthy());
    await fireEvent.changeText(view.getByPlaceholderText("Повідомлення"), "текст");
    await fireEvent.press(view.getByTestId("send-button"));

    expect(view.queryByTestId("attachment-draft")).toBeNull();
    expect(view.getByPlaceholderText("Повідомлення").props.value).toBe("");
  });

  it("keeps the file when the message never left the device", async () => {
    const view = await renderComposer({ onSend: jest.fn(() => false) });

    await pick(view, "gallery");
    await waitFor(() => expect(view.getByTestId("attachment-draft")).toBeTruthy());
    await fireEvent.press(view.getByTestId("send-button"));

    expect(view.getByTestId("attachment-draft")).toBeTruthy();
  });

  it("stops the upload when the cross is tapped, rather than just hiding it", async () => {
    const uploads = heldUploads();
    const view = await renderComposer();

    await pick(view, "gallery");
    await waitFor(() => expect(view.getByTestId("attachment-draft")).toBeTruthy());
    await fireEvent.press(view.getByTestId("cancel-attachment"));

    expect(uploads[0].aborted).toBe(true);
    expect(view.queryByTestId("attachment-draft")).toBeNull();
  });

  it("leaves nothing behind when the picker was dismissed", async () => {
    mockPickPhoto.mockResolvedValue(null);
    const view = await renderComposer();

    await pick(view, "gallery");

    expect(view.queryByTestId("attachment-draft")).toBeNull();
    expect(mockUpload).not.toHaveBeenCalled();
  });

  it("says so when the upload failed, and refuses to send it", async () => {
    mockUpload.mockRejectedValue(new Error("network"));
    const onSend = jest.fn(() => true);
    const view = await renderComposer({ onSend });

    await pick(view, "gallery");
    await waitFor(() => expect(view.getByText("Не вдалося завантажити")).toBeTruthy());
    await fireEvent.press(view.getByTestId("send-button"));

    expect(onSend).not.toHaveBeenCalled();
  });

  it("never lets a replaced upload finish into the draft that replaced it", async () => {
    const uploads = heldUploads();
    const onSend = jest.fn(() => true);
    const view = await renderComposer({ onSend });

    await pick(view, "gallery");
    await waitFor(() => expect(view.getByText("IMG_0042.jpg")).toBeTruthy());
    await pick(view, "file");
    await waitFor(() => expect(view.getByText("План.pdf")).toBeTruthy());

    await uploads[0].finish("att-photo");

    expect(view.getByText("План.pdf")).toBeTruthy();
    await fireEvent.press(view.getByTestId("send-button"));
    expect(onSend).not.toHaveBeenCalled();

    await uploads[1].finish("att-doc");
    await fireEvent.press(view.getByTestId("send-button"));

    expect(onSend).toHaveBeenCalledWith("", expect.objectContaining({ id: "att-doc" }));
  });

  it("holds a caption back until its photo is up, rather than sending it alone", async () => {
    const uploads = heldUploads();
    const onSend = jest.fn(() => true);
    const view = await renderComposer({ onSend });

    await pick(view, "gallery");
    await waitFor(() => expect(view.getByTestId("attachment-draft")).toBeTruthy());
    await fireEvent.changeText(view.getByPlaceholderText("Повідомлення"), "ось графік");
    await fireEvent.press(view.getByTestId("send-button"));

    expect(onSend).not.toHaveBeenCalled();
    expect(view.getByTestId("attachment-draft")).toBeTruthy();

    await uploads[0].finish("att-7");
    await fireEvent.press(view.getByTestId("send-button"));

    expect(onSend).toHaveBeenCalledWith("ось графік", expect.objectContaining({ id: "att-7" }));
  });

  it("does not turn a failed photo into a text message the person never wrote", async () => {
    mockUpload.mockRejectedValue(new Error("network"));
    const onSend = jest.fn(() => true);
    const view = await renderComposer({ onSend });

    await pick(view, "gallery");
    await waitFor(() => expect(view.getByText("Не вдалося завантажити")).toBeTruthy());
    await fireEvent.changeText(view.getByPlaceholderText("Повідомлення"), "ось графік");
    await fireEvent.press(view.getByTestId("send-button"));

    expect(onSend).not.toHaveBeenCalled();
    expect(view.getByTestId("attachment-draft")).toBeTruthy();
  });

  it("sends the caption alone once the cross says to", async () => {
    mockUpload.mockRejectedValue(new Error("network"));
    const onSend = jest.fn(() => true);
    const view = await renderComposer({ onSend });

    await pick(view, "gallery");
    await waitFor(() => expect(view.getByText("Не вдалося завантажити")).toBeTruthy());
    await fireEvent.changeText(view.getByPlaceholderText("Повідомлення"), "ось графік");
    await fireEvent.press(view.getByTestId("cancel-attachment"));
    await fireEvent.press(view.getByTestId("send-button"));

    expect(onSend).toHaveBeenCalledWith("ось графік", null);
  });

  it("lets an edit through while a file is still going up beneath it", async () => {
    heldUploads();
    const onEdit = jest.fn();
    const onSend = jest.fn(() => true);
    const view = await renderComposer({ onSend, onEdit });

    await pick(view, "gallery");
    await waitFor(() => expect(view.getByTestId("attachment-draft")).toBeTruthy());
    await view.rerender(
      <Composer
        onSend={onSend}
        onEdit={onEdit}
        onTyping={jest.fn()}
        bottomInset={0}
        editing={{ id: "m1", text: "було" }}
      />,
    );
    await fireEvent.changeText(view.getByPlaceholderText("Повідомлення"), "стало");
    await fireEvent.press(view.getByTestId("send-button"));

    expect(onEdit).toHaveBeenCalledWith("стало");
  });

  it("stops the first upload when a second file replaces it", async () => {
    const uploads = heldUploads();
    const view = await renderComposer();

    await pick(view, "gallery");
    await waitFor(() => expect(view.getByText("IMG_0042.jpg")).toBeTruthy());
    await pick(view, "file");
    await waitFor(() => expect(view.getByText("План.pdf")).toBeTruthy());

    expect(uploads[0].aborted).toBe(true);
    expect(uploads[1].aborted).toBe(false);
  });

  it("says so when the picker itself refused, instead of doing nothing at all", async () => {
    mockPickPhoto.mockRejectedValue(new Error("permission denied"));
    const view = await renderComposer();

    await pick(view, "gallery");
    await waitFor(() => expect(view.getByTestId("attach-error")).toBeTruthy());

    expect(view.queryByTestId("attachment-draft")).toBeNull();
  });

  it("takes that complaint back down when the next try gets somewhere", async () => {
    mockPickPhoto.mockRejectedValueOnce(new Error("permission denied"));
    const view = await renderComposer();

    await pick(view, "gallery");
    await waitFor(() => expect(view.getByTestId("attach-error")).toBeTruthy());
    await pick(view, "gallery");

    await waitFor(() => expect(view.getByTestId("attachment-draft")).toBeTruthy());
    expect(view.queryByTestId("attach-error")).toBeNull();
  });

  it("says which formats work when the browser could not read the picture", async () => {
    mockPickPhoto.mockRejectedValue(new UnsupportedImageError("nope"));
    const view = await renderComposer();

    await pick(view, "gallery");

    await waitFor(() =>
      expect(view.getByText("Це зображення не вдалося прочитати. Надішліть JPEG або PNG.")).toBeTruthy(),
    );
  });

  it("hides the paperclip while editing, because an edit only changes text", async () => {
    const view = await renderComposer({ editing: { id: "m1", text: "було" } });

    expect(view.queryByTestId("attach-button")).toBeNull();
  });
});

describe("what a refused upload tells the person to do next", () => {
  it("says the file is too big, and how big it may be", async () => {
    mockUpload.mockRejectedValue(new ApiError(413, "file_too_large", "too big"));
    const view = await renderComposer();

    await pick(view, "file");

    await waitFor(() => expect(view.getByText("Файл завеликий — максимум 25 МБ")).toBeTruthy());
  });

  it("says the kind of file is wrong, which is a different problem entirely", async () => {
    mockUpload.mockRejectedValue(new ApiError(415, "unsupported_file", "nope"));
    const view = await renderComposer();

    await pick(view, "file");

    await waitFor(() => expect(view.getByText("Цей тип файлу не підтримується")).toBeTruthy());
  });

  it("offers no second try for either, because the same file fails the same way", async () => {
    for (const error of [
      new ApiError(413, "file_too_large", "too big"),
      new ApiError(415, "unsupported_file", "nope"),
    ]) {
      mockUpload.mockRejectedValue(error);
      const view = await renderComposer();

      await pick(view, "file");
      await waitFor(() => expect(view.getByTestId("attachment-draft")).toBeTruthy());

      expect(view.queryByTestId("retry-upload")).toBeNull();
    }
  });

  it("blames the connection when there was none, and offers to try again", async () => {
    mockUpload.mockRejectedValue(new ApiError(0, "network", "network request failed"));
    const view = await renderComposer();

    await pick(view, "file");

    await waitFor(() => expect(view.getByText(/Немає зв'язку з сервером/)).toBeTruthy());
    expect(view.getByTestId("retry-upload")).toBeTruthy();
  });

  it("sends the same file again on that second try, without asking for it twice", async () => {
    mockUpload.mockRejectedValueOnce(new ApiError(0, "network", "network request failed"));
    const view = await renderComposer();

    await pick(view, "file");
    await waitFor(() => expect(view.getByTestId("retry-upload")).toBeTruthy());

    mockUpload.mockResolvedValue({ id: "att-2", kind: "file" });
    await fireEvent.press(view.getByTestId("retry-upload"));

    await waitFor(() => expect(view.queryByTestId("retry-upload")).toBeNull());
    expect(mockPickDocument).toHaveBeenCalledTimes(1);
    expect(mockUpload).toHaveBeenCalledTimes(2);
    expect(mockUpload.mock.calls[1][0]).toEqual(DOC);
  });

  it("lets the message go once the second try got the file up", async () => {
    mockUpload.mockRejectedValueOnce(new ApiError(0, "network", "network request failed"));
    const onSend = jest.fn(() => true);
    const view = await renderComposer({ onSend });

    await pick(view, "file");
    await waitFor(() => expect(view.getByTestId("retry-upload")).toBeTruthy());
    await fireEvent.press(view.getByTestId("send-button"));
    expect(onSend).not.toHaveBeenCalled();

    mockUpload.mockResolvedValue({ id: "att-2", kind: "file" });
    await fireEvent.press(view.getByTestId("retry-upload"));
    await waitFor(() => expect(view.queryByTestId("retry-upload")).toBeNull());
    await fireEvent.press(view.getByTestId("send-button"));

    expect(onSend).toHaveBeenCalledWith("", expect.objectContaining({ id: "att-2" }));
  });

  it("still offers a second try when the server was the one having a moment", async () => {
    mockUpload.mockRejectedValue(new ApiError(503, "service_busy", "come back in a moment"));
    const view = await renderComposer();

    await pick(view, "file");

    await waitFor(() => expect(view.getByTestId("retry-upload")).toBeTruthy());
  });

  it("keeps the caption through a failure and a retry, rather than eating it", async () => {
    mockUpload.mockRejectedValueOnce(new ApiError(0, "network", "network request failed"));
    const onSend = jest.fn(() => true);
    const view = await renderComposer({ onSend });

    await pick(view, "file");
    await fireEvent.changeText(view.getByPlaceholderText("Повідомлення"), "ось план");
    await waitFor(() => expect(view.getByTestId("retry-upload")).toBeTruthy());

    mockUpload.mockResolvedValue({ id: "att-2", kind: "file" });
    await fireEvent.press(view.getByTestId("retry-upload"));
    await waitFor(() => expect(view.queryByTestId("retry-upload")).toBeNull());
    await fireEvent.press(view.getByTestId("send-button"));

    expect(onSend).toHaveBeenCalledWith("ось план", expect.objectContaining({ id: "att-2" }));
  });

  it("hides the paperclip while editing, because an edit only changes text", async () => {
    const view = await renderComposer({ editing: { id: "m1", text: "було" } });

    expect(view.queryByTestId("attach-button")).toBeNull();
  });
});
