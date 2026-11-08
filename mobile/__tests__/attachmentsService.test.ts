const mockPickImage = jest.fn();
const mockPickCamera = jest.fn();
const mockPickFile = jest.fn();
const mockCameraAllowed = jest.fn(async () => ({ granted: true }));
const mockResize = jest.fn();
const mockSave = jest.fn(async () => ({ uri: "file:///tmp/out.jpg" }));

jest.mock("expo-image-picker", () => ({
  launchImageLibraryAsync: (...args: unknown[]) => mockPickImage(...args),
  launchCameraAsync: (...args: unknown[]) => mockPickCamera(...args),
  requestCameraPermissionsAsync: () => mockCameraAllowed(),
}));

jest.mock("expo-document-picker", () => ({
  getDocumentAsync: (...args: unknown[]) => mockPickFile(...args),
}));

jest.mock("expo-image-manipulator", () => ({
  SaveFormat: { JPEG: "jpeg" },
  ImageManipulator: {
    manipulate: () => {
      const context = {
        resize: (size: unknown) => {
          mockResize(size);
          return context;
        },
        renderAsync: async () => ({ saveAsync: mockSave }),
      };
      return context;
    },
  },
}));

jest.mock("@/services/token", () => ({ getToken: async () => "jwt-token" }));

const mockDownload = jest.fn(async (_url: string, _to: unknown, _options: unknown) => ({
  uri: "file:///cache/att-1-plan.pdf",
}));
const mockShareAsync = jest.fn(async (_uri: string, _options: unknown) => {});
const mockOpenURL = jest.fn(async () => {});

jest.mock("expo-file-system", () => {
  class MockFile {
    parts: unknown[];
    constructor(...parts: unknown[]) {
      this.parts = parts;
    }
    static downloadFileAsync(url: string, destination: unknown, options: unknown) {
      return mockDownload(url, destination, options);
    }
  }
  return { Paths: { cache: "file:///cache/" }, File: MockFile };
});

jest.mock("expo-sharing", () => ({
  shareAsync: (uri: string, options: unknown) => mockShareAsync(uri, options),
}));

import { STRINGS, UI_LANGS } from "@/i18n/strings";
import { ApiError } from "@/services/api";
import { API_URL } from "@/services/config";
import {
  CameraDeniedError,
  MAX_UPLOAD_BYTES,
  pickCamera,
  pickDocument,
  pickPhoto,
  requestDocumentTranslation,
  shareAttachment,
  shareTranslation,
  targetSize,
  UnsupportedImageError,
  uploadAttachment,
} from "@/services/attachments";

class FakeUpload {
  onprogress: ((event: { lengthComputable: boolean; loaded: number; total: number }) => void) | null =
    null;
}

let announce: ((request: FakeRequest) => void) | null = null;

function whenSent(): Promise<FakeRequest> {
  return new Promise((resolve) => {
    announce = resolve;
  });
}

class FakeRequest {
  static last: FakeRequest;
  upload = new FakeUpload();
  headers: Record<string, string> = {};
  method = "";
  url = "";
  sent: unknown = null;
  status = 201;
  responseText = "{}";
  onload: (() => void) | null = null;
  onerror: (() => void) | null = null;
  ontimeout: (() => void) | null = null;
  onabort: (() => void) | null = null;

  constructor() {
    FakeRequest.last = this;
  }

  open(method: string, url: string) {
    this.method = method;
    this.url = url;
  }

  setRequestHeader(name: string, value: string) {
    this.headers[name] = value;
  }

  send(body: unknown) {
    this.sent = body;
    announce?.(this);
  }

  abort() {
    this.onabort?.();
  }

  finish(status: number, body: unknown) {
    this.status = status;
    this.responseText = JSON.stringify(body);
    this.onload?.();
  }
}

const ATTACHMENT = {
  id: "att-1",
  kind: "image",
  file_name: "photo.jpg",
  content_type: "image/jpeg",
  size_bytes: 2048,
  width: 1600,
  height: 1200,
};

function blobOfSize(size: number) {
  return { size } as Blob;
}

beforeEach(() => {
  jest.clearAllMocks();
  announce = null;
  mockSave.mockResolvedValue({ uri: "file:///tmp/out.jpg" });
  (global as unknown as { XMLHttpRequest: unknown }).XMLHttpRequest = FakeRequest;
  (global as unknown as { fetch: unknown }).fetch = jest.fn(async () => ({
    blob: async () => blobOfSize(1024),
  }));
});

describe("choosing what to resize a photo to", () => {
  it("shrinks the longer edge, whichever it is", () => {
    expect(targetSize(4000, 3000)).toEqual({ width: 1600 });
    expect(targetSize(3000, 4000)).toEqual({ height: 1600 });
  });

  it("leaves a photo that is already small enough alone", () => {
    expect(targetSize(1200, 900)).toBeNull();
    expect(targetSize(1600, 1200)).toBeNull();
  });

  it("does not enlarge anything, which costs bytes and shows nothing", () => {
    expect(targetSize(320, 240)).toBeNull();
  });

  it("survives a picker that could not say how big the image is", () => {
    expect(targetSize(0, 0)).toBeNull();
  });
});

describe("picking a photo", () => {
  it("uploads a jpeg whatever the phone had, which is what makes an iPhone work", async () => {
    mockPickImage.mockResolvedValue({
      canceled: false,
      assets: [{ uri: "file:///photos/IMG_0042.HEIC", width: 4032, height: 3024, fileName: "IMG_0042.HEIC" }],
    });

    const picked = await pickPhoto();

    expect(picked).toEqual({
      uri: "file:///tmp/out.jpg",
      name: "IMG_0042.jpg",
      mimeType: "image/jpeg",
    });
  });

  it("resizes a big photo and leaves a small one at its own size", async () => {
    mockPickImage.mockResolvedValue({
      canceled: false,
      assets: [{ uri: "file:///photos/big.jpg", width: 4032, height: 3024, fileName: "big.jpg" }],
    });
    await pickPhoto();
    expect(mockResize).toHaveBeenCalledWith({ width: 1600 });

    mockResize.mockClear();
    mockPickImage.mockResolvedValue({
      canceled: false,
      assets: [{ uri: "file:///photos/small.jpg", width: 800, height: 600, fileName: "small.jpg" }],
    });
    await pickPhoto();

    expect(mockResize).not.toHaveBeenCalled();
  });

  it("names a photo the picker could not name", async () => {
    mockPickImage.mockResolvedValue({
      canceled: false,
      assets: [{ uri: "file:///photos/9F1C.heic", width: 100, height: 100 }],
    });

    expect((await pickPhoto())?.name).toBe("9F1C.jpg");
  });

  it("answers nothing when the person changed their mind", async () => {
    mockPickImage.mockResolvedValue({ canceled: true, assets: null });

    expect(await pickPhoto()).toBeNull();
  });

  it("names the real problem when a browser cannot read the picture", async () => {
    const { Platform } = require("react-native");
    const was = Platform.OS;
    Object.defineProperty(Platform, "OS", { value: "web", configurable: true });
    mockPickImage.mockRejectedValue(new Error("Unsupported file type: . Only images"));

    await expect(pickPhoto()).rejects.toBeInstanceOf(UnsupportedImageError);

    Object.defineProperty(Platform, "OS", { value: was, configurable: true });
  });

  it("does not blame the format on a phone, where any picture is readable", async () => {
    mockPickImage.mockRejectedValue(new Error("permission denied"));

    await expect(pickPhoto()).rejects.not.toBeInstanceOf(UnsupportedImageError);
  });
});

describe("taking a photo with the camera", () => {
  const shot = (over: Record<string, unknown> = {}) => ({
    canceled: false,
    assets: [{ uri: "file:///camera/IMG_9001.HEIC", width: 4032, height: 3024, ...over }],
  });

  it("goes through the same shrink and re-encode as one from the gallery", async () => {
    mockPickCamera.mockResolvedValue(shot());

    const picked = await pickCamera();

    // The camera is where the biggest files on the phone come from — a 12 MP frame
    // sent untouched is the one upload most likely to reach the 25 MB ceiling.
    expect(mockResize).toHaveBeenCalledWith({ width: 1600 });
    expect(picked).toEqual({
      uri: "file:///tmp/out.jpg",
      name: "IMG_9001.jpg",
      mimeType: "image/jpeg",
    });
  });

  it("asks the camera for a picture, not the library", async () => {
    mockPickCamera.mockResolvedValue(shot());

    await pickCamera();

    expect(mockPickCamera).toHaveBeenCalledWith(
      expect.objectContaining({ mediaTypes: ["images"], exif: false }),
    );
    expect(mockPickImage).not.toHaveBeenCalled();
  });

  it("answers nothing when the shot was not taken", async () => {
    mockPickCamera.mockResolvedValue({ canceled: true, assets: null });

    expect(await pickCamera()).toBeNull();
  });

  it("asks for the camera before opening it, because iOS refuses a camera nobody allowed", async () => {
    mockPickCamera.mockResolvedValue(shot());

    await pickCamera();

    expect(mockCameraAllowed).toHaveBeenCalled();
    expect(mockCameraAllowed.mock.invocationCallOrder[0]).toBeLessThan(
      mockPickCamera.mock.invocationCallOrder[0],
    );
  });

  it("says the camera was refused rather than opening it anyway", async () => {
    mockCameraAllowed.mockResolvedValueOnce({ granted: false });

    await expect(pickCamera()).rejects.toBeInstanceOf(CameraDeniedError);
    expect(mockPickCamera).not.toHaveBeenCalled();
  });
});

describe("picking a document", () => {
  it("keeps the name and the type the system gave it", async () => {
    mockPickFile.mockResolvedValue({
      canceled: false,
      assets: [{ uri: "file:///docs/звіт.pdf", name: "Звіт за квартал.pdf", mimeType: "application/pdf" }],
    });

    expect(await pickDocument()).toEqual({
      uri: "file:///docs/звіт.pdf",
      name: "Звіт за квартал.pdf",
      mimeType: "application/pdf",
    });
  });

  it("reads the type off the name when the system gave none", async () => {
    mockPickFile.mockResolvedValue({
      canceled: false,
      assets: [{ uri: "file:///docs/plan.PDF", name: "План.PDF" }],
    });

    expect((await pickDocument())?.mimeType).toBe("application/pdf");
  });

  it("keeps the system's own answer when there is one", async () => {
    mockPickFile.mockResolvedValue({
      canceled: false,
      assets: [{ uri: "file:///docs/x.pdf", name: "x.pdf", mimeType: "application/pdf" }],
    });

    expect((await pickDocument())?.mimeType).toBe("application/pdf");
  });

  it("guesses nothing for a name that says nothing", async () => {
    mockPickFile.mockResolvedValue({
      canceled: false,
      assets: [{ uri: "file:///docs/thing", name: "thing" }],
    });

    expect((await pickDocument())?.mimeType).toBe("application/octet-stream");
  });

  it("answers nothing when the person changed their mind", async () => {
    mockPickFile.mockResolvedValue({ canceled: true, assets: null });

    expect(await pickDocument()).toBeNull();
  });
});

describe("uploading", () => {
  const file = { uri: "file:///tmp/out.jpg", name: "Звіт.pdf", mimeType: "application/pdf" };

  it("sends the file as the body, under its own type and name", async () => {
    const sent = whenSent();
    const upload = uploadAttachment(file);
    const request = await sent;

    request.finish(201, ATTACHMENT);

    await expect(upload).resolves.toEqual(ATTACHMENT);
    expect(request.method).toBe("POST");
    expect(request.url).toMatch(/\/attachments$/);
    expect(request.headers["Content-Type"]).toBe("application/pdf");
    expect(request.headers.Authorization).toBe("Bearer jwt-token");
    expect(request.sent).toEqual({ size: 1024 });
  });

  it("percent-encodes the name, because a header cannot carry Ukrainian", async () => {
    const sent = whenSent();
    const upload = uploadAttachment(file);
    const request = await sent;
    request.finish(201, ATTACHMENT);
    await upload;

    const sentName = request.headers["X-File-Name"];
    expect(sentName).toBe(encodeURIComponent("Звіт.pdf"));
    expect(decodeURIComponent(sentName)).toBe("Звіт.pdf");
  });

  it("tells the person the same limit the code enforces, in every language", () => {
    const megabytes = String(MAX_UPLOAD_BYTES / 1024 / 1024);

    for (const lang of UI_LANGS) {
      expect(STRINGS.attach_too_large[lang]).toContain(megabytes);
    }
  });

  it("refuses a file over the limit without uploading it first", async () => {
    (global as unknown as { fetch: jest.Mock }).fetch = jest.fn(async () => ({
      blob: async () => blobOfSize(MAX_UPLOAD_BYTES + 1),
    }));
    let reached = false;
    announce = (request) => {
      reached = true;
      request.finish(201, ATTACHMENT);
    };

    await expect(uploadAttachment(file)).rejects.toMatchObject({ status: 413 });
    expect(reached).toBe(false);
  });

  it("passes the server's refusal through, so the screen can name it", async () => {
    const sent = whenSent();
    const upload = uploadAttachment(file);
    (await sent).finish(415, {
      error: { code: "unsupported_file", message: "that kind of file is not accepted" },
    });

    await expect(upload).rejects.toMatchObject({ status: 415, code: "unsupported_file" });
  });

  it("reports how much has gone, which fetch cannot do", async () => {
    const seen: number[] = [];
    const sent = whenSent();
    const upload = uploadAttachment(file, { onProgress: (f) => seen.push(f) });
    const request = await sent;

    request.upload.onprogress?.({ lengthComputable: true, loaded: 50, total: 200 });
    request.upload.onprogress?.({ lengthComputable: false, loaded: 0, total: 0 });
    request.finish(201, ATTACHMENT);
    await upload;

    expect(seen).toEqual([0.25]);
  });

  it("can be called off, and says so in its own words", async () => {
    const controller = new AbortController();
    const sent = whenSent();
    const upload = uploadAttachment(file, { signal: controller.signal });
    await sent;

    controller.abort();

    await expect(upload).rejects.toMatchObject({ code: "cancelled" });
  });

  it("sends nothing when it was called off while the file was still being read", async () => {
    const controller = new AbortController();
    let read!: () => void;
    (global as unknown as { fetch: unknown }).fetch = jest.fn(
      () => new Promise((resolve) => (read = () => resolve({ blob: async () => blobOfSize(1024) }))),
    );
    const requests: unknown[] = [];
    announce = (request) => requests.push(request);
    const upload = uploadAttachment(file, { signal: controller.signal });

    controller.abort();
    read();

    await expect(upload).rejects.toMatchObject({ code: "cancelled" });
    expect(requests).toEqual([]);
  });

  it("turns a dead network into the same error the rest of the app knows", async () => {
    const sent = whenSent();
    const upload = uploadAttachment(file);
    (await sent).onerror?.();

    const error = await upload.catch((e) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error.code).toBe("network");
  });
});

describe("handing a file to the system", () => {
  const doc = { id: "att-1", file_name: "План.pdf", content_type: "application/pdf" };

  it("fetches the bytes itself, so the signed link never leaves the app", async () => {
    await shareAttachment(doc);

    const [url, , options] = mockDownload.mock.calls[0] as [string, unknown, any];
    expect(url).toBe(`${API_URL}/attachments/att-1`);
    expect(options.headers).toEqual({ Authorization: "Bearer jwt-token" });
    expect(mockShareAsync).toHaveBeenCalledWith("file:///cache/att-1-plan.pdf", {
      mimeType: "application/pdf",
    });
  });

  it("opens the address on the web, where the page is the browser", async () => {
    const { Platform, Linking } = require("react-native");
    const was = Platform.OS;
    Object.defineProperty(Platform, "OS", { value: "web", configurable: true });
    const open = jest.spyOn(Linking, "openURL").mockImplementation(mockOpenURL);

    await shareAttachment(doc);

    expect(mockOpenURL).toHaveBeenCalledWith(`${API_URL}/attachments/att-1`);
    expect(mockDownload).not.toHaveBeenCalled();

    open.mockRestore();
    Object.defineProperty(Platform, "OS", { value: was, configurable: true });
  });
});

describe("translating a document", () => {
  const DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document";

  it("orders the translation from the file's own address, and nothing else", async () => {
    const fetch = jest.fn(async (_url: string, _init: RequestInit) => ({
      ok: true,
      status: 202,
      json: async () => ({ status: "pending", target_lang: "uk" }),
    }));
    (global as unknown as { fetch: unknown }).fetch = fetch;

    await requestDocumentTranslation("att-1");

    const [url, init] = fetch.mock.calls[0];
    expect(url).toBe(`${API_URL}/attachments/att-1/translate`);
    expect(init.method).toBe("POST");
    expect(init.body).toBeUndefined();
  });

  it("saves the translation under its own name and type, not the original's", async () => {
    await shareTranslation({
      id: "att-1",
      file_name: "План.pdf",
      content_type: "application/pdf",
      translation: { status: "done", target_lang: "uk", file_name: "План.uk.docx", content_type: DOCX },
    });

    const [url, destination] = mockDownload.mock.calls[0] as [string, { parts: string[] }, unknown];
    expect(url).toBe(`${API_URL}/attachments/att-1/translated`);
    expect(destination.parts[1]).toMatch(/План\.uk\.docx$/);
    expect(mockShareAsync).toHaveBeenCalledWith(expect.any(String), { mimeType: DOCX });
  });
});
