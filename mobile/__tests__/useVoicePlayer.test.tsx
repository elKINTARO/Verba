import * as Audio from "expo-audio";
import { act, renderHook } from "@testing-library/react-native";
import { AppState, Platform } from "react-native";

const mockFetch = jest.fn();

jest.mock("@/services/voicePlayback", () => ({
  ...jest.requireActual("@/services/voicePlayback"),
  fetchVoice: (...args: unknown[]) => mockFetch(...args),
}));

import { useVoicePlayer } from "@/hooks/useVoicePlayer";

const VOICE = { id: "att-1", content_type: "audio/mp4" };
const OTHER = { id: "att-2", content_type: "audio/mp4" };

let player: {
  replace: jest.Mock;
  play: jest.Mock;
  pause: jest.Mock;
  seekTo: jest.Mock;
};
let status: { currentTime: number; didJustFinish: boolean };
let backgrounded: ((state: string) => void) | null = null;

beforeEach(() => {
  jest.clearAllMocks();
  player = {
    replace: jest.fn(),
    play: jest.fn(),
    pause: jest.fn(),
    seekTo: jest.fn(async () => {}),
  };
  status = { currentTime: 0, didJustFinish: false };
  (Audio.useAudioPlayer as jest.Mock).mockImplementation(() => player);
  (Audio.useAudioPlayerStatus as jest.Mock).mockImplementation(() => status);
  (Audio.setAudioModeAsync as jest.Mock).mockResolvedValue(undefined);
  mockFetch.mockResolvedValue("file:///cache/voice/att-1.m4a");
  jest.spyOn(AppState, "addEventListener").mockImplementation(((
    _event: string,
    listener: (state: string) => void,
  ) => {
    backgrounded = listener;
    return { remove: jest.fn() };
  }) as never);
});

afterEach(() => {
  jest.restoreAllMocks();
  backgrounded = null;
});

async function mount(voice = VOICE, durationMs = 23_400) {
  return await renderHook(() => useVoicePlayer(voice, durationMs));
}

it("shows the length it was told before anything is downloaded", async () => {
  const { result } = await mount();

  expect(result.current.phase).toBe("idle");
  expect(result.current.durationMs).toBe(23_400);
  expect(result.current.positionMs).toBe(0);
  expect(mockFetch).not.toHaveBeenCalled();
});

it("downloads the file the first time, then plays it from the phone", async () => {
  const { result } = await mount();

  await act(async () => void (await result.current.toggle()));

  expect(mockFetch).toHaveBeenCalledWith(VOICE);
  expect(player.replace).toHaveBeenCalledWith({ uri: "file:///cache/voice/att-1.m4a" });
  expect(player.play).toHaveBeenCalledTimes(1);
  expect(result.current.phase).toBe("playing");
});

it("pauses on a second press and resumes without downloading again", async () => {
  const { result } = await mount();
  await act(async () => void (await result.current.toggle()));

  await act(async () => void (await result.current.toggle()));
  expect(player.pause).toHaveBeenCalled();
  expect(result.current.phase).toBe("paused");

  await act(async () => void (await result.current.toggle()));
  expect(mockFetch).toHaveBeenCalledTimes(1);
  expect(player.play).toHaveBeenCalledTimes(2);
});

it("lets only one recording play: starting another stops the first", async () => {
  const first = await mount(VOICE);
  const second = await mount(OTHER);
  await act(async () => void (await first.result.current.toggle()));
  expect(first.result.current.phase).toBe("playing");

  await act(async () => void (await second.result.current.toggle()));

  expect(first.result.current.phase).toBe("paused");
  expect(second.result.current.phase).toBe("playing");
});

it("offers to try again when the download fails, and tries again", async () => {
  mockFetch.mockRejectedValueOnce(new Error("offline"));
  const { result } = await mount();

  await act(async () => void (await result.current.toggle()));
  expect(result.current.phase).toBe("failed");
  expect(player.play).not.toHaveBeenCalled();

  await act(async () => void (await result.current.toggle()));
  expect(mockFetch).toHaveBeenCalledTimes(2);
  expect(result.current.phase).toBe("playing");
});

it("reports the position in milliseconds while it plays", async () => {
  const { result, rerender } = await mount();
  await act(async () => void (await result.current.toggle()));

  status.currentTime = 7.4;
  await rerender({});

  expect(result.current.positionMs).toBe(7400);
});

it("goes back to the start when it ends", async () => {
  const { result, rerender } = await mount();
  await act(async () => void (await result.current.toggle()));

  status = { currentTime: 23.4, didJustFinish: true };
  await rerender({});

  expect(player.seekTo).toHaveBeenCalledWith(0);
  expect(result.current.phase).toBe("paused");
});

it("seeks by a fraction of the length it was told, once the file is loaded", async () => {
  const { result } = await mount();
  await act(async () => result.current.seekTo(0.5));
  expect(player.seekTo).not.toHaveBeenCalled();

  await act(async () => void (await result.current.toggle()));
  await act(async () => result.current.seekTo(0.5));

  expect(player.seekTo).toHaveBeenCalledWith(11.7);
});

it("stops when the app goes to the background", async () => {
  const { result } = await mount();
  await act(async () => void (await result.current.toggle()));

  await act(async () => void backgrounded?.("background"));

  expect(player.pause).toHaveBeenCalled();
  expect(result.current.phase).toBe("paused");
});

it("stops when the bubble leaves the screen", async () => {
  const { result, unmount } = await mount();
  await act(async () => void (await result.current.toggle()));
  player.pause.mockClear();

  await unmount();

  expect(player.pause).toHaveBeenCalled();
});

describe("a recording made in a web browser", () => {
  const WEBM = { id: "att-9", content_type: "audio/webm" };
  const realOS = Platform.OS;
  afterEach(() => Object.defineProperty(Platform, "OS", { value: realOS, configurable: true }));

  it("is called unplayable on an iPhone, without downloading it", async () => {
    Object.defineProperty(Platform, "OS", { value: "ios", configurable: true });
    const { result } = await renderHook(() => useVoicePlayer(WEBM, 5000));

    await act(async () => void (await result.current.toggle()));

    expect(result.current.unplayable).toBe(true);
    expect(result.current.phase).toBe("failed");
    expect(mockFetch).not.toHaveBeenCalled();
  });

  it("plays on Android", async () => {
    Object.defineProperty(Platform, "OS", { value: "android", configurable: true });
    const { result } = await renderHook(() => useVoicePlayer(WEBM, 5000));

    await act(async () => void (await result.current.toggle()));

    expect(result.current.unplayable).toBe(false);
    expect(player.play).toHaveBeenCalled();
  });
});
