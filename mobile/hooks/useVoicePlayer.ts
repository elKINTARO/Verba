import { useAudioPlayer, useAudioPlayerStatus } from "expo-audio";
import { useCallback, useEffect, useRef, useState } from "react";
import { AppState, Platform } from "react-native";

import {
  claimPlayback,
  fetchVoice,
  releasePlayback,
  type PlayableVoice,
} from "@/services/voicePlayback";
import { enterPlaybackMode } from "@/services/voiceRecorder";

export type VoicePlayback = "idle" | "loading" | "playing" | "paused" | "failed";

export function useVoicePlayer(voice: PlayableVoice, durationMs: number) {
  const unplayable = Platform.OS === "ios" && voice.content_type === "audio/webm";
  const player = useAudioPlayer(null);
  const status = useAudioPlayerStatus(player);
  const [phase, setPhase] = useState<VoicePlayback>("idle");
  const loaded = useRef(false);
  const alive = useRef(true);
  const attempt = useRef(0);

  const pause = useCallback(() => {
    attempt.current += 1;
    try {
      player.pause();
    } catch {}
    if (alive.current) setPhase((now) => (now === "loading" ? "idle" : now === "playing" ? "paused" : now));
  }, [player]);

  const toggle = useCallback(async () => {
    if (unplayable) return;
    if (phase === "playing") return pause();
    if (phase === "loading") return;
    const mine = ++attempt.current;
    claimPlayback(voice.id, pause);
    try {
      if (!loaded.current) {
        setPhase("loading");
        const uri = await fetchVoice(voice);
        if (mine !== attempt.current || !alive.current) return;
        player.replace({ uri });
        loaded.current = true;
      }
      await enterPlaybackMode().catch(() => {});
      player.play();
      setPhase("playing");
    } catch {
      loaded.current = false;
      releasePlayback(voice.id);
      if (mine === attempt.current && alive.current) setPhase("failed");
    }
  }, [pause, phase, player, unplayable, voice]);

  const seekTo = useCallback(
    (fraction: number) => {
      if (!loaded.current || !Number.isFinite(fraction)) return;
      const clamped = Math.min(Math.max(fraction, 0), 1);
      void player.seekTo((clamped * durationMs) / 1000);
    },
    [durationMs, player],
  );

  useEffect(() => {
    if (!status.didJustFinish) return;
    void player.seekTo(0);
    releasePlayback(voice.id);
    setPhase("paused");
  }, [player, status.didJustFinish, voice.id]);

  useEffect(() => {
    alive.current = true;
    const subscription = AppState.addEventListener("change", (state) => {
      if (state !== "active") pause();
    });
    return () => {
      alive.current = false;
      subscription.remove();
      attempt.current += 1;
      releasePlayback(voice.id);
      try {
        player.pause();
      } catch {}
    };
  }, [pause, player, voice.id]);

  return {
    phase: unplayable ? ("failed" as const) : phase,
    unplayable,
    positionMs: phase === "idle" || phase === "failed" ? 0 : Math.round(status.currentTime * 1000),
    durationMs,
    toggle,
    seekTo,
  };
}
