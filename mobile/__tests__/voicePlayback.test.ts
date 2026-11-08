const mockDownload = jest.fn();
const mockToken = jest.fn();
const state = { fileExists: false, dirExists: true, deleted: [] as string[], moved: [] as string[][], created: 0 };

jest.mock("expo-file-system", () => {
  class MockFile {
    uri: string;
    constructor(...parts: unknown[]) {
      this.uri = parts.map((part) => (typeof part === "string" ? part : (part as { uri: string }).uri)).join("/");
    }
    get exists() {
      return state.fileExists;
    }
    delete() {
      state.deleted.push(this.uri);
    }
    async move(destination: { uri: string }) {
      state.moved.push([this.uri, destination.uri]);
    }
    static downloadFileAsync(url: string, destination: unknown, options: unknown) {
      return mockDownload(url, destination, options);
    }
  }
  class MockDirectory {
    uri: string;
    constructor(...parts: unknown[]) {
      this.uri = parts.map((part) => (typeof part === "string" ? part : (part as { uri: string }).uri)).join("/");
    }
    get exists() {
      return state.dirExists;
    }
    create() {
      state.created += 1;
    }
    delete() {
      state.deleted.push(this.uri);
    }
  }
  return { Paths: { cache: { uri: "file:///cache" } }, File: MockFile, Directory: MockDirectory };
});

const mockCookie = { on: false };

jest.mock("@/services/token", () => ({
  getToken: () => mockToken(),
  get COOKIE_SESSION() {
    return mockCookie.on;
  },
}));

import { Platform } from "react-native";

import { claimPlayback, fetchVoice, forgetVoiceCache, releasePlayback } from "@/services/voicePlayback";

const VOICE = { id: "att-1", content_type: "audio/mp4" };

beforeEach(() => {
  jest.clearAllMocks();
  Object.assign(state, { fileExists: false, dirExists: true, deleted: [], moved: [], created: 0 });
  mockToken.mockResolvedValue("tok");
  mockDownload.mockImplementation(async (_url, destination) => destination);
});

it("downloads with the session token, into a folder of its own, named after the file", async () => {
  const uri = await fetchVoice(VOICE);

  const [url, , options] = mockDownload.mock.calls[0];
  expect(url).toMatch(/\/attachments\/att-1$/);
  expect(options.headers).toEqual({ Authorization: "Bearer tok" });
  expect(uri).toBe("file:///cache/voice/att-1.m4a");
});

it("names a browser recording by what it is", async () => {
  const uri = await fetchVoice({ id: "att-2", content_type: "audio/webm" });

  expect(uri).toBe("file:///cache/voice/att-2.webm");
});

it("does not download what it already has", async () => {
  state.fileExists = true;

  const uri = await fetchVoice(VOICE);

  expect(mockDownload).not.toHaveBeenCalled();
  expect(uri).toBe("file:///cache/voice/att-1.m4a");
});

it("removes a half-downloaded file when the download breaks", async () => {
  mockDownload.mockRejectedValue(new Error("offline"));

  await expect(fetchVoice(VOICE)).rejects.toThrow("offline");

  expect(state.deleted).toEqual(["file:///cache/voice/att-1.m4a.part"]);
});

it("downloads beside the final name and moves it into place only when complete", async () => {
  await fetchVoice(VOICE);

  expect(mockDownload.mock.calls[0][1].uri).toBe("file:///cache/voice/att-1.m4a.part");
  expect(state.moved).toEqual([["file:///cache/voice/att-1.m4a.part", "file:///cache/voice/att-1.m4a"]]);
});

it("lets a second press share the download already running instead of reading a half file", async () => {
  let finish!: () => void;
  mockDownload.mockImplementation(
    (_url, destination) => new Promise((resolve) => (finish = () => resolve(destination))),
  );

  const first = fetchVoice(VOICE);
  const second = fetchVoice(VOICE);
  await new Promise((resolve) => setImmediate(resolve));
  finish();

  expect(await first).toBe(await second);
  expect(mockDownload).toHaveBeenCalledTimes(1);
});

it("throws away a download that finishes after the session ended", async () => {
  let finish!: () => void;
  mockDownload.mockImplementation(
    (_url, destination) => new Promise((resolve) => (finish = () => resolve(destination))),
  );
  const pending = fetchVoice(VOICE);
  await new Promise((resolve) => setImmediate(resolve));

  forgetVoiceCache();
  finish();

  await expect(pending).rejects.toThrow("cleared");
  expect(state.moved).toEqual([]);
  expect(state.deleted).toContain("file:///cache/voice/att-1.m4a.part");
});

it("deletes the whole folder when the session ends", () => {
  forgetVoiceCache();

  expect(state.deleted).toEqual(["file:///cache/voice"]);
});

it("stops whatever was playing when the session ends", () => {
  const stop = jest.fn();
  claimPlayback("att-1", stop);

  forgetVoiceCache();

  expect(stop).toHaveBeenCalledTimes(1);
});

it("tells the previous player to stop when another starts, and not itself", () => {
  const first = jest.fn();
  const second = jest.fn();
  claimPlayback("att-1", first);

  claimPlayback("att-1", first);
  expect(first).not.toHaveBeenCalled();

  claimPlayback("att-2", second);
  expect(first).toHaveBeenCalledTimes(1);

  releasePlayback("att-2");
  claimPlayback("att-3", jest.fn());
  expect(second).not.toHaveBeenCalled();
});


describe("in a browser", () => {
  const realOS = Platform.OS;
  const created: string[] = [];
  const revoked: string[] = [];

  beforeEach(() => {
    Object.defineProperty(Platform, "OS", { value: "web", configurable: true });
    created.length = 0;
    revoked.length = 0;
    (global as any).URL.createObjectURL = jest.fn(() => {
      created.push(`blob:${created.length}`);
      return created[created.length - 1];
    });
    (global as any).URL.revokeObjectURL = jest.fn((url: string) => revoked.push(url));
    (global as any).fetch = jest.fn(async () => ({ ok: true, arrayBuffer: async () => new ArrayBuffer(4) }));
    (global as any).Blob = class { constructor(public parts: unknown[], public options: { type: string }) {} };
  });

  afterEach(() => {
    Object.defineProperty(Platform, "OS", { value: realOS, configurable: true });
    mockCookie.on = false;
    forgetVoiceCache();
  });

  it("plays straight from the address when the session is a cookie", async () => {
    mockCookie.on = true;

    expect(await fetchVoice(VOICE)).toMatch(/\/attachments\/att-1$/);
    expect(fetch).not.toHaveBeenCalled();
  });

  it("fetches with the token and plays a blob when the session is a token, once", async () => {
    const first = await fetchVoice(VOICE);
    const second = await fetchVoice(VOICE);

    expect(first).toBe("blob:0");
    expect(second).toBe("blob:0");
    expect(fetch).toHaveBeenCalledTimes(1);
    expect((fetch as jest.Mock).mock.calls[0][1].headers).toEqual({ Authorization: "Bearer tok" });
  });

  it("gives up on a refusal instead of playing an error page", async () => {
    (fetch as jest.Mock).mockResolvedValue({ ok: false, status: 403 });

    await expect(fetchVoice(VOICE)).rejects.toThrow("403");
  });

  it("drops a download that finishes after the session ended instead of keeping its blob", async () => {
    let arrive!: () => void;
    (fetch as jest.Mock).mockImplementation(
      () => new Promise((resolve) => (arrive = () => resolve({ ok: true, arrayBuffer: async () => new ArrayBuffer(4) }))),
    );
    const pending = fetchVoice(VOICE);
    await new Promise((resolve) => setImmediate(resolve));

    forgetVoiceCache();
    arrive();

    await expect(pending).rejects.toThrow("cleared");
    expect(created).toEqual([]);
  });

  it("lets the blobs go when the session ends", async () => {
    await fetchVoice(VOICE);

    forgetVoiceCache();

    expect(revoked).toEqual(["blob:0"]);
  });
});
