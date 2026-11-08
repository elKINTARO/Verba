import {
  MAX_RECORDING_MS,
  MIN_RECORDING_MS,
  SPEECH_OPTIONS,
  isWorthSending,
  lengthOf,
} from "@/services/voiceRecorder";

it("records speech, not music: one channel, 16 kHz, about 32 kbit/s, AAC in an m4a", () => {
  expect(SPEECH_OPTIONS.numberOfChannels).toBe(1);
  expect(SPEECH_OPTIONS.sampleRate).toBe(16000);
  expect(SPEECH_OPTIONS.bitRate).toBe(32000);
  expect(SPEECH_OPTIONS.extension).toBe(".m4a");
  expect(SPEECH_OPTIONS.android.audioEncoder).toBe("aac");
});

it("keeps five minutes of speech under the size the server accepts", () => {
  const bytes = (SPEECH_OPTIONS.bitRate / 8) * (MAX_RECORDING_MS / 1000);

  expect(bytes).toBeLessThan(10 * 1024 * 1024);
});

it("limits match the server's: 0.5 s to 5 minutes", () => {
  expect(MIN_RECORDING_MS).toBe(500);
  expect(MAX_RECORDING_MS).toBe(300_000);
});

it("measures from a start time, never beyond the ceiling and never below zero", () => {
  expect(lengthOf(1000, 4200)).toBe(3200);
  expect(lengthOf(0, 10 * MAX_RECORDING_MS)).toBe(MAX_RECORDING_MS);
  expect(lengthOf(5000, 4000)).toBe(0);
});

it("sends half a second and more, and nothing shorter", () => {
  expect(isWorthSending(499)).toBe(false);
  expect(isWorthSending(500)).toBe(true);
});
