import { act, renderHook } from "@testing-library/react-native";

const mockCookie = { on: true };
const mockFetch = jest.fn();

jest.mock("@/services/token", () => ({
  getToken: async () => "tok",
  get COOKIE_SESSION() {
    return mockCookie.on;
  },
}));

jest.mock("@/services/voicePlayback", () => ({
  ...jest.requireActual("@/services/voicePlayback"),
  fetchVoice: (...args: unknown[]) => mockFetch(...args),
}));

import { useVoicePlayer } from "@/hooks/useVoicePlayer.web";
import { claimPlayback } from "@/services/voicePlayback";

const VOICE = { id: "att-1", content_type: "audio/webm" };

class FakeAudio {
  static made: FakeAudio[] = [];
  src = "";
  preload = "";
  currentTime = 0;
  ontimeupdate: (() => void) | null = null;
  onended: (() => void) | null = null;
  onerror: (() => void) | null = null;
  play = jest.fn(async () => {});
  pause = jest.fn();
  load = jest.fn();
  removeAttribute = jest.fn();
  constructor() {
    FakeAudio.made.push(this);
  }
}

beforeEach(() => {
  FakeAudio.made = [];
  mockCookie.on = true;
  mockFetch.mockResolvedValue("blob:1");
  (global as any).Audio = FakeAudio;
  (global as any).document = {
    visibilityState: "visible",
    addEventListener: jest.fn(),
    removeEventListener: jest.fn(),
  };
});

afterEach(() => {
  delete (global as any).Audio;
  delete (global as any).document;
});

const mount = () => renderHook(() => useVoicePlayer(VOICE, 23_400));

it("starts playing from the address of the file when the session is a cookie, with no download first", async () => {
  const { result } = await mount();

  await act(async () => void (await result.current.toggle()));

  const [audio] = FakeAudio.made;
  expect(audio.src).toMatch(/\/attachments\/att-1$/);
  expect(audio.play).toHaveBeenCalledTimes(1);
  expect(mockFetch).not.toHaveBeenCalled();
  expect(result.current.phase).toBe("playing");
});

it("downloads first when the session is a token, because an audio tag cannot send one", async () => {
  mockCookie.on = false;
  const { result } = await mount();

  await act(async () => void (await result.current.toggle()));

  expect(FakeAudio.made[0].src).toBe("blob:1");
  expect(result.current.phase).toBe("playing");
});

it("says so, and offers another try, when the browser refuses to play", async () => {
  const { result } = await mount();
  await act(async () => void (FakeAudio.made.length = 0));
  (global as any).Audio = class extends FakeAudio {
    play = jest.fn(async () => {
      throw new Error("NotSupportedError");
    });
  };

  await act(async () => void (await result.current.toggle()));

  expect(result.current.phase).toBe("failed");
  expect(result.current.positionMs).toBe(0);
});

it("says so when the file turns out not to be audio it can decode", async () => {
  const { result } = await mount();
  await act(async () => void (await result.current.toggle()));

  await act(async () => void FakeAudio.made[0].onerror?.());

  expect(result.current.phase).toBe("failed");
});

it("follows the real position of the sound, not a guess", async () => {
  const { result } = await mount();
  await act(async () => void (await result.current.toggle()));

  FakeAudio.made[0].currentTime = 3.2;
  await act(async () => void FakeAudio.made[0].ontimeupdate?.());

  expect(result.current.positionMs).toBe(3200);
});

it("pauses on a second press and resumes the same sound", async () => {
  const { result } = await mount();
  await act(async () => void (await result.current.toggle()));

  await act(async () => void (await result.current.toggle()));
  expect(FakeAudio.made[0].pause).toHaveBeenCalled();
  expect(result.current.phase).toBe("paused");

  await act(async () => void (await result.current.toggle()));
  expect(FakeAudio.made).toHaveLength(1);
  expect(FakeAudio.made[0].play).toHaveBeenCalledTimes(2);
});

it("goes back to the start when it ends", async () => {
  const { result } = await mount();
  await act(async () => void (await result.current.toggle()));

  await act(async () => void FakeAudio.made[0].onended?.());

  expect(result.current.phase).toBe("paused");
  expect(result.current.positionMs).toBe(0);
});

it("is not marked as failed when another voice message interrupts it while it starts", async () => {
  const { result } = await mount();
  let reject!: (error: Error) => void;
  (global as any).Audio = class extends FakeAudio {
    play = jest.fn(() => new Promise<void>((_, fail) => (reject = fail)));
  };
  let pending!: Promise<void>;
  await act(async () => void (pending = result.current.toggle()));
  expect(result.current.phase).toBe("loading");

  await act(async () => {
    claimPlayback("att-2", jest.fn());
    reject(new Error("AbortError"));
    await pending;
  });

  expect(result.current.phase).toBe("idle");
});

it("does not start sound that was paused while the download was still running", async () => {
  mockCookie.on = false;
  let arrive!: (uri: string) => void;
  mockFetch.mockReturnValue(new Promise<string>((resolve) => (arrive = resolve)));
  const { result } = await mount();
  let pending!: Promise<void>;
  await act(async () => void (pending = result.current.toggle()));

  await act(async () => {
    claimPlayback("att-2", jest.fn());
    arrive("blob:9");
    await pending;
  });

  expect(FakeAudio.made[0].play).not.toHaveBeenCalled();
  expect(result.current.phase).toBe("idle");
});

it("leaves no sound behind when the message leaves the screen during the download", async () => {
  mockCookie.on = false;
  let arrive!: (uri: string) => void;
  mockFetch.mockReturnValue(new Promise<string>((resolve) => (arrive = resolve)));
  const { result, unmount } = await mount();
  let pending!: Promise<void>;
  await act(async () => void (pending = result.current.toggle()));

  await unmount();
  await act(async () => {
    arrive("blob:9");
    await pending;
  });

  expect(FakeAudio.made[0].play).not.toHaveBeenCalled();
});
