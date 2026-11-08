import { Platform } from "react-native";

import { discardRecording, pickWebMime, recordedType, webSupport } from "@/services/voiceRecorder";

const realOS = Platform.OS;
const globals = global as unknown as Record<string, unknown>;

function browser(supported: string[]) {
  globals.MediaRecorder = { isTypeSupported: (type: string) => supported.includes(type) };
}

beforeEach(() => {
  Object.defineProperty(Platform, "OS", { value: "web", configurable: true });
});

afterEach(() => {
  Object.defineProperty(Platform, "OS", { value: realOS, configurable: true });
  delete globals.MediaRecorder;
  delete globals.window;
});

describe("the format the browser records in", () => {
  it("prefers mp4, which every phone can play", () => {
    browser(["audio/mp4", "audio/webm", "audio/webm;codecs=opus"]);

    expect(pickWebMime()).toBe("audio/mp4");
  });

  it("falls back to webm with opus, then plain webm", () => {
    browser(["audio/webm;codecs=opus", "audio/webm"]);
    expect(pickWebMime()).toBe("audio/webm;codecs=opus");

    browser(["audio/webm"]);
    expect(pickWebMime()).toBe("audio/webm");
  });

  it("is nothing at all when the browser cannot record", () => {
    expect(pickWebMime()).toBeNull();
    browser(["audio/ogg"]);
    expect(pickWebMime()).toBeNull();
  });
});

describe("whether the browser can record at all", () => {
  it("says yes when a format works", () => {
    browser(["audio/webm"]);

    expect(webSupport()).toBe("ok");
  });

  it("says a page without https cannot, which is not the same as a browser that cannot", () => {
    browser(["audio/webm"]);
    globals.window = { isSecureContext: false };

    expect(webSupport()).toBe("insecure");
  });

  it("says a browser without MediaRecorder cannot", () => {
    expect(webSupport()).toBe("unsupported");
  });

  it("never gets in the way on a phone", () => {
    Object.defineProperty(Platform, "OS", { value: "ios", configurable: true });

    expect(webSupport()).toBe("ok");
  });
});

describe("what the recording turned out to be", () => {
  it("is what the browser actually wrote, without the codec detail", async () => {
    globals.fetch = jest.fn(async () => ({ blob: async () => ({ type: "audio/webm;codecs=opus" }) }));

    expect(await recordedType("blob:1")).toBe("audio/webm");
  });

  it("falls back to what was asked for when the blob does not say", async () => {
    browser(["audio/webm"]);
    globals.fetch = jest.fn(async () => ({ blob: async () => ({ type: "" }) }));

    expect(await recordedType("blob:1")).toBe("audio/webm");
  });

  it("is mp4 on a phone without looking", async () => {
    Object.defineProperty(Platform, "OS", { value: "ios", configurable: true });

    expect(await recordedType("file:///x.m4a")).toBe("audio/mp4");
  });
});

it("lets the browser free a discarded recording", () => {
  const revoke = jest.fn();
  (global as any).URL.revokeObjectURL = revoke;

  discardRecording("blob:1");

  expect(revoke).toHaveBeenCalledWith("blob:1");
});
