import {
  AudioQuality,
  IOSOutputFormat,
  getRecordingPermissionsAsync,
  requestRecordingPermissionsAsync,
  setAudioModeAsync,
  type RecordingOptions,
} from "expo-audio";
import { File } from "expo-file-system";
import { Linking, Platform } from "react-native";

export const MAX_RECORDING_MS = 300_000;
export const MIN_RECORDING_MS = 500;

const WEB_TYPES = ["audio/mp4", "audio/webm;codecs=opus", "audio/webm"];

export function pickWebMime(): string | null {
  if (typeof MediaRecorder === "undefined") return null;
  return WEB_TYPES.find((type) => MediaRecorder.isTypeSupported(type)) ?? null;
}

export type WebSupport = "ok" | "insecure" | "unsupported";

export function webSupport(): WebSupport {
  if (Platform.OS !== "web") return "ok";
  if (typeof window !== "undefined" && window.isSecureContext === false) return "insecure";
  if (typeof MediaRecorder === "undefined" || !pickWebMime()) return "unsupported";
  return "ok";
}

export async function recordedType(uri: string): Promise<string> {
  if (Platform.OS !== "web") return "audio/mp4";
  try {
    const blob = await (await fetch(uri)).blob();
    const base = blob.type.split(";")[0];
    if (base === "audio/mp4" || base === "audio/webm") return base;
  } catch {}
  return pickWebMime()?.split(";")[0] ?? "audio/webm";
}

export const SPEECH_OPTIONS: RecordingOptions = {
  extension: ".m4a",
  sampleRate: 16000,
  numberOfChannels: 1,
  bitRate: 32000,
  android: { outputFormat: "mpeg4", audioEncoder: "aac" },
  ios: {
    outputFormat: IOSOutputFormat.MPEG4AAC,
    audioQuality: AudioQuality.MEDIUM,
    linearPCMBitDepth: 16,
    linearPCMIsBigEndian: false,
    linearPCMIsFloat: false,
  },
  web: { mimeType: pickWebMime() ?? "audio/webm", bitsPerSecond: 32000 },
};

export type MicrophoneAccess = "granted" | "denied" | "blocked";

export interface FinishedRecording {
  uri: string;
  durationMs: number;
  mimeType: string;
}

export async function askForMicrophone(): Promise<MicrophoneAccess> {
  const current = await getRecordingPermissionsAsync();
  if (current.granted) return "granted";
  if (!current.canAskAgain) return "blocked";
  const answer = await requestRecordingPermissionsAsync();
  if (answer.granted) return "granted";
  return answer.canAskAgain ? "denied" : "blocked";
}

export function openMicrophoneSettings(): void {
  Linking.openSettings().catch(() => {});
}

export function enterRecordingMode(): Promise<void> {
  return setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true });
}

export function enterPlaybackMode(): Promise<void> {
  return setAudioModeAsync({ allowsRecording: false, playsInSilentMode: true });
}

export function lengthOf(startedAt: number, now: number): number {
  return Math.min(Math.max(now - startedAt, 0), MAX_RECORDING_MS);
}

export function isWorthSending(durationMs: number): boolean {
  return durationMs >= MIN_RECORDING_MS;
}

export function discardRecording(uri: string | null | undefined): void {
  if (!uri) return;
  if (Platform.OS === "web") {
    URL.revokeObjectURL(uri);
    return;
  }
  try {
    new File(uri).delete();
  } catch {}
}
