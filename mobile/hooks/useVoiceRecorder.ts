import { useAudioRecorder } from "expo-audio";
import { useCallback, useEffect, useRef, useState } from "react";
import { AppState, Platform } from "react-native";

import { feelHold } from "@/services/haptics";
import {
  MAX_RECORDING_MS,
  SPEECH_OPTIONS,
  askForMicrophone,
  discardRecording,
  enterPlaybackMode,
  enterRecordingMode,
  isWorthSending,
  lengthOf,
  openMicrophoneSettings,
  recordedType,
  webSupport,
  type FinishedRecording,
} from "@/services/voiceRecorder";

export type VoiceState = "idle" | "requesting" | "recording" | "stopped";
export type VoiceProblem = "denied" | "blocked" | "failed" | "insecure" | "unsupported";

const TICK_MS = 100;

export function useVoiceRecorder() {
  const recorder = useAudioRecorder(SPEECH_OPTIONS);
  const [state, setState] = useState<VoiceState>("idle");
  const [elapsedMs, setElapsedMs] = useState(0);
  const [problem, setProblem] = useState<VoiceProblem | null>(null);

  const current = useRef<VoiceState>("idle");
  const startedAt = useRef(0);
  const ticker = useRef<ReturnType<typeof setInterval> | null>(null);
  const kept = useRef<FinishedRecording | null>(null);
  const alive = useRef(true);
  const attempt = useRef(0);
  const starting = useRef(false);
  const closing = useRef(false);

  const move = useCallback((next: VoiceState) => {
    current.current = next;
    if (alive.current) setState(next);
  }, []);

  const stopTicking = useCallback(() => {
    if (ticker.current) clearInterval(ticker.current);
    ticker.current = null;
  }, []);

  const halt = useCallback(async (): Promise<FinishedRecording | null> => {
    stopTicking();
    const durationMs = lengthOf(startedAt.current, Date.now());
    let stopped = true;
    try {
      await recorder.stop();
    } catch {
      stopped = false;
    }
    const uri = stopped ? recorder.uri : null;
    enterPlaybackMode().catch(() => {});
    if (!uri) return null;
    return { uri, durationMs, mimeType: await recordedType(uri) };
  }, [recorder, stopTicking]);

  const reset = useCallback(() => {
    stopTicking();
    kept.current = null;
    if (alive.current) setElapsedMs(0);
    move("idle");
  }, [move, stopTicking]);

  const autoStop = useCallback(async () => {
    if (closing.current) return;
    closing.current = true;
    try {
      feelHold();
      const result = await halt();
      if (!result) {
        reset();
        if (alive.current) setProblem("failed");
        return;
      }
      if (!alive.current) return discardRecording(result.uri);
      kept.current = result;
      setElapsedMs(result.durationMs);
      move("stopped");
    } finally {
      closing.current = false;
    }
  }, [halt, move, reset]);

  const abandon = useCallback(async () => {
    try {
      recorder.record();
      await recorder.stop();
      discardRecording(recorder.uri);
    } catch {}
    enterPlaybackMode().catch(() => {});
  }, [recorder]);

  const start = useCallback(async () => {
    if (current.current !== "idle" || starting.current) return;
    starting.current = true;
    const mine = ++attempt.current;
    setProblem(null);
    const support = webSupport();
    if (support !== "ok") {
      starting.current = false;
      return setProblem(support);
    }
    setElapsedMs(0);
    move("requesting");
    try {
      const access = await askForMicrophone();
      if (mine !== attempt.current) return;
      if (access !== "granted") {
        setProblem(access);
        return move("idle");
      }
      await enterRecordingMode();
      await recorder.prepareToRecordAsync();
      if (mine !== attempt.current) return await abandon();
      recorder.record();
      startedAt.current = Date.now();
      move("recording");
      ticker.current = setInterval(() => {
        const elapsed = lengthOf(startedAt.current, Date.now());
        if (alive.current) setElapsedMs(elapsed);
        if (elapsed >= MAX_RECORDING_MS) {
          stopTicking();
          void autoStop();
        }
      }, TICK_MS);
    } catch {
      enterPlaybackMode().catch(() => {});
      if (mine !== attempt.current) return;
      setProblem("failed");
      move("idle");
    } finally {
      starting.current = false;
    }
  }, [abandon, autoStop, move, recorder, stopTicking]);

  const finish = useCallback(async (): Promise<FinishedRecording | null> => {
    if (current.current === "stopped") {
      const result = kept.current;
      reset();
      return result;
    }
    if (current.current !== "recording" || closing.current) return null;
    closing.current = true;
    attempt.current += 1;
    try {
      const result = await halt();
      reset();
      if (!result) {
        if (alive.current) setProblem("failed");
        return null;
      }
      if (!alive.current || !isWorthSending(result.durationMs)) {
        discardRecording(result.uri);
        return null;
      }
      return result;
    } finally {
      closing.current = false;
    }
  }, [halt, reset]);

  const cancel = useCallback(async () => {
    if (closing.current) return;
    attempt.current += 1;
    if (current.current === "recording") discardRecording((await halt())?.uri);
    else if (current.current === "stopped") discardRecording(kept.current?.uri);
    reset();
  }, [halt, reset]);

  const cancelRef = useRef(cancel);
  cancelRef.current = cancel;

  useEffect(() => {
    alive.current = true;
    const subscription = AppState.addEventListener("change", (next) => {
      if (next === "background" && current.current !== "requesting") void cancelRef.current();
    });
    const leaving = () => void cancelRef.current();
    if (Platform.OS === "web") window.addEventListener("pagehide", leaving);
    return () => {
      alive.current = false;
      subscription.remove();
      if (Platform.OS === "web") window.removeEventListener("pagehide", leaving);
      void cancelRef.current();
    };
  }, []);

  const dismissProblem = useCallback(() => setProblem(null), []);

  return {
    state,
    elapsedMs,
    problem,
    start,
    finish,
    cancel,
    openSettings: openMicrophoneSettings,
    dismissProblem,
  };
}
