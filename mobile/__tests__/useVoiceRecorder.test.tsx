import * as Audio from "expo-audio";
import { act, renderHook } from "@testing-library/react-native";
import { AppState, Linking } from "react-native";

import { useVoiceRecorder } from "@/hooks/useVoiceRecorder";
import * as haptics from "@/services/haptics";
import { MAX_RECORDING_MS } from "@/services/voiceRecorder";

const mockDeleted: string[] = [];

jest.mock("expo-file-system", () => ({
  File: function File(this: { path: string; delete: () => void }, path: string) {
    this.path = path;
    this.delete = () => {
      mockDeleted.push(path);
    };
  },
  Paths: {},
}));

const permissions = Audio.getRecordingPermissionsAsync as jest.Mock;
const request = Audio.requestRecordingPermissionsAsync as jest.Mock;
const setMode = Audio.setAudioModeAsync as jest.Mock;

let recorder: {
  prepareToRecordAsync: jest.Mock;
  record: jest.Mock;
  stop: jest.Mock;
  uri: string | null;
};
let backgrounded: ((state: string) => void) | null = null;
let hold: jest.SpyInstance;

const advance = (ms: number) => act(async () => void jest.advanceTimersByTime(ms));

async function recording() {
  const hook = await renderHook(() => useVoiceRecorder());
  await act(async () => void (await hook.result.current.start()));
  return hook;
}

beforeEach(() => {
  jest.useFakeTimers();
  mockDeleted.length = 0;
  recorder = {
    prepareToRecordAsync: jest.fn(async () => {}),
    record: jest.fn(),
    stop: jest.fn(async () => {}),
    uri: "file:///cache/voice.m4a",
  };
  (Audio.useAudioRecorder as jest.Mock).mockReturnValue(recorder);
  permissions.mockResolvedValue({ granted: true, canAskAgain: true });
  request.mockReset();
  setMode.mockReset();
  setMode.mockResolvedValue(undefined);
  hold = jest.spyOn(haptics, "feelHold").mockImplementation(() => {});
  jest.spyOn(AppState, "addEventListener").mockImplementation(((
    _event: string,
    listener: (state: string) => void,
  ) => {
    backgrounded = listener;
    return { remove: jest.fn() };
  }) as never);
});

afterEach(() => {
  jest.useRealTimers();
  jest.restoreAllMocks();
  backgrounded = null;
});

it("goes from idle to recording and counts the time", async () => {
  const { result } = await recording();

  expect(result.current.state).toBe("recording");
  expect(recorder.record).toHaveBeenCalledTimes(1);
  await advance(2300);
  expect(result.current.elapsedMs).toBeGreaterThanOrEqual(2300);
});

it("switches the phone's audio to recording first and back to playback after", async () => {
  const { result } = await recording();
  expect(setMode).toHaveBeenLastCalledWith({ allowsRecording: true, playsInSilentMode: true });

  await advance(1000);
  await act(async () => void (await result.current.finish()));

  expect(setMode).toHaveBeenLastCalledWith({ allowsRecording: false, playsInSilentMode: true });
});

it("hands back the file and the length when it is finished", async () => {
  const { result } = await recording();
  await advance(3000);

  let finished: unknown;
  await act(async () => void (finished = await result.current.finish()));

  expect(finished).toEqual({ uri: "file:///cache/voice.m4a", durationMs: 3000, mimeType: "audio/mp4" });
  expect(result.current.state).toBe("idle");
  expect(mockDeleted).toEqual([]);
});

it("throws away a recording shorter than half a second without a fuss", async () => {
  const { result } = await recording();
  await advance(300);

  let finished: unknown = "unset";
  await act(async () => void (finished = await result.current.finish()));

  expect(finished).toBeNull();
  expect(mockDeleted).toEqual(["file:///cache/voice.m4a"]);
  expect(result.current.problem).toBeNull();
  expect(result.current.state).toBe("idle");
});

it("cancels, deletes the file and sends nothing", async () => {
  const { result } = await recording();
  await advance(2000);

  await act(async () => void (await result.current.cancel()));

  expect(mockDeleted).toEqual(["file:///cache/voice.m4a"]);
  expect(result.current.state).toBe("idle");
  expect(result.current.elapsedMs).toBe(0);
});

it("stops by itself at five minutes, buzzes, and keeps the recording for the person to send", async () => {
  const { result } = await recording();

  await advance(MAX_RECORDING_MS + 500);

  expect(result.current.state).toBe("stopped");
  expect(result.current.elapsedMs).toBe(MAX_RECORDING_MS);
  expect(hold).toHaveBeenCalledTimes(1);
  expect(recorder.stop).toHaveBeenCalledTimes(1);

  let finished: unknown;
  await act(async () => void (finished = await result.current.finish()));
  expect(finished).toEqual({
    uri: "file:///cache/voice.m4a",
    durationMs: MAX_RECORDING_MS,
    mimeType: "audio/mp4",
  });
  expect(mockDeleted).toEqual([]);
});

it("explains a refusal the person can still change their mind about", async () => {
  permissions.mockResolvedValue({ granted: false, canAskAgain: true });
  request.mockResolvedValue({ granted: false, canAskAgain: true });
  const { result } = await renderHook(() => useVoiceRecorder());

  await act(async () => void (await result.current.start()));

  expect(result.current.problem).toBe("denied");
  expect(result.current.state).toBe("idle");
  expect(recorder.record).not.toHaveBeenCalled();
});

it("sends the person to the settings when the phone will not ask again", async () => {
  permissions.mockResolvedValue({ granted: false, canAskAgain: false });
  const openSettings = jest.spyOn(Linking, "openSettings").mockResolvedValue(undefined);
  const { result } = await renderHook(() => useVoiceRecorder());

  await act(async () => void (await result.current.start()));
  expect(result.current.problem).toBe("blocked");
  expect(request).not.toHaveBeenCalled();

  await act(async () => result.current.openSettings());
  expect(openSettings).toHaveBeenCalledTimes(1);
});

it("reports a recorder that cannot start instead of hanging", async () => {
  recorder.prepareToRecordAsync.mockRejectedValue(new Error("busy"));
  const { result } = await renderHook(() => useVoiceRecorder());

  await act(async () => void (await result.current.start()));

  expect(result.current.problem).toBe("failed");
  expect(result.current.state).toBe("idle");
});

it("cancels when the app goes to the background, and does not send the draft", async () => {
  const { result } = await recording();
  await advance(2000);

  await act(async () => void backgrounded?.("background"));

  expect(result.current.state).toBe("idle");
  expect(mockDeleted).toEqual(["file:///cache/voice.m4a"]);
});

it("cancels when the screen is left while recording", async () => {
  const { unmount } = await recording();
  await advance(2000);

  await unmount();

  expect(recorder.stop).toHaveBeenCalled();
  expect(mockDeleted).toEqual(["file:///cache/voice.m4a"]);
});

it("ignores a second tap while a recording is running", async () => {
  const { result } = await recording();

  await act(async () => void (await result.current.start()));

  expect(recorder.record).toHaveBeenCalledTimes(1);
});

it("tells a browser without https why it cannot record, and does not touch the microphone", async () => {
  const web = jest.requireActual("react-native").Platform;
  const real = web.OS;
  Object.defineProperty(web, "OS", { value: "web", configurable: true });
  (global as any).window = { isSecureContext: false, addEventListener: jest.fn(), removeEventListener: jest.fn() };
  try {
    permissions.mockClear();
    const { result } = await renderHook(() => useVoiceRecorder());

    await act(async () => void (await result.current.start()));

    expect(result.current.problem).toBe("insecure");
    expect(permissions).not.toHaveBeenCalled();
    expect(recorder.record).not.toHaveBeenCalled();
  } finally {
    Object.defineProperty(web, "OS", { value: real, configurable: true });
    delete (global as any).window;
  }
});

const settle = () =>
  act(async () => {
    for (let i = 0; i < 10; i++) await Promise.resolve();
  });

it("lets go of the microphone and the audio mode when cancelled while it is still being prepared", async () => {
  let ready!: () => void;
  recorder.prepareToRecordAsync.mockReturnValue(new Promise<void>((resolve) => (ready = resolve)));
  const { result } = await renderHook(() => useVoiceRecorder());
  let started!: Promise<void>;
  await act(async () => void (started = result.current.start()));
  await settle();
  expect(recorder.prepareToRecordAsync).toHaveBeenCalled();

  await act(async () => void (await result.current.cancel()));
  await act(async () => {
    ready();
    await started;
  });

  expect(recorder.stop).toHaveBeenCalledTimes(1);
  expect(setMode).toHaveBeenLastCalledWith({ allowsRecording: false, playsInSilentMode: true });
  expect(mockDeleted).toEqual(["file:///cache/voice.m4a"]);
  expect(result.current.state).toBe("idle");
});

it("gives the audio mode back when the recorder fails to prepare", async () => {
  recorder.prepareToRecordAsync.mockRejectedValue(new Error("busy"));
  const { result } = await renderHook(() => useVoiceRecorder());

  await act(async () => void (await result.current.start()));

  expect(setMode).toHaveBeenLastCalledWith({ allowsRecording: false, playsInSilentMode: true });
});

it("keeps going when the permission dialog sends the app to the background", async () => {
  let answer!: (value: { granted: boolean; canAskAgain: boolean }) => void;
  permissions.mockReturnValue(new Promise((resolve) => (answer = resolve)));
  const { result } = await renderHook(() => useVoiceRecorder());
  let started!: Promise<void>;
  await act(async () => void (started = result.current.start()));
  expect(result.current.state).toBe("requesting");

  await act(async () => void backgrounded?.("background"));
  await act(async () => {
    answer({ granted: true, canAskAgain: true });
    await started;
  });

  expect(result.current.state).toBe("recording");
  expect(recorder.record).toHaveBeenCalledTimes(1);
});

it("does not cancel for a pulled-down notification shade", async () => {
  const { result } = await recording();

  await act(async () => void backgrounded?.("inactive"));

  expect(result.current.state).toBe("recording");
  expect(mockDeleted).toEqual([]);
});

it("says so, and does not hand back an old file, when the recorder cannot be stopped", async () => {
  const { result } = await recording();
  await advance(2000);
  recorder.stop.mockRejectedValue(new Error("inactive"));

  let finished: unknown = "unset";
  await act(async () => void (finished = await result.current.finish()));

  expect(finished).toBeNull();
  expect(result.current.problem).toBe("failed");
  expect(result.current.state).toBe("idle");
});

it("stops once when send is pressed twice", async () => {
  const { result } = await recording();
  await advance(2000);

  const answers: unknown[] = [];
  await act(async () => {
    const first = result.current.finish();
    const second = result.current.finish();
    answers.push(await first, await second);
  });

  expect(recorder.stop).toHaveBeenCalledTimes(1);
  expect(answers.filter(Boolean)).toHaveLength(1);
});
