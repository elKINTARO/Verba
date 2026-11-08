import { useCallback, useEffect, useRef, useState } from "react";

import type { VoicePlayback } from "@/hooks/useVoicePlayer";
import { attachmentUrl } from "@/services/attachments";
import { COOKIE_SESSION } from "@/services/token";
import {
  claimPlayback,
  fetchVoice,
  releasePlayback,
  type PlayableVoice,
} from "@/services/voicePlayback";

export function useVoicePlayer(voice: PlayableVoice, durationMs: number) {
  const [phase, setPhase] = useState<VoicePlayback>("idle");
  const [positionMs, setPositionMs] = useState(0);
  const element = useRef<HTMLAudioElement | null>(null);
  const alive = useRef(true);
  const attempt = useRef(0);

  const drop = useCallback(() => {
    const audio = element.current;
    element.current = null;
    if (!audio) return;
    audio.pause();
    audio.removeAttribute("src");
    audio.load();
  }, []);

  const pause = useCallback(() => {
    attempt.current += 1;
    element.current?.pause();
    if (alive.current) setPhase((now) => (now === "loading" ? "idle" : now === "playing" ? "paused" : now));
  }, []);

  const fail = useCallback(() => {
    drop();
    releasePlayback(voice.id);
    if (alive.current) setPhase("failed");
  }, [drop, voice.id]);

  const toggle = useCallback(async () => {
    if (phase === "playing") return pause();
    if (phase === "loading") return;
    claimPlayback(voice.id, pause);
    const mine = ++attempt.current;

    let audio = element.current;
    if (!audio) {
      audio = new Audio();
      audio.preload = "auto";
      audio.ontimeupdate = () => alive.current && setPositionMs(Math.round((audio?.currentTime ?? 0) * 1000));
      audio.onended = () => {
        if (!alive.current) return;
        releasePlayback(voice.id);
        setPositionMs(0);
        setPhase("paused");
        if (element.current) element.current.currentTime = 0;
      };
      audio.onerror = () => {
        if (__DEV__) {
          console.warn("voice playback failed", {
            code: audio?.error?.code,
            message: audio?.error?.message,
            type: voice.content_type,
          });
        }
        fail();
      };
      element.current = audio;
      if (COOKIE_SESSION) audio.src = attachmentUrl(voice.id);
    }

    setPhase("loading");
    try {
      if (!audio.src) {
        const source = await fetchVoice(voice);
        if (mine !== attempt.current || !alive.current) return;
        audio.src = source;
      }
      await audio.play();
      if (mine === attempt.current && alive.current) setPhase("playing");
    } catch (error) {
      if (mine !== attempt.current) return;
      if (__DEV__) console.warn("voice playback could not start", error);
      fail();
    }
  }, [fail, pause, phase, voice]);

  const seekTo = useCallback(
    (fraction: number) => {
      const audio = element.current;
      if (!audio || !Number.isFinite(fraction) || !Number.isFinite(durationMs)) return;
      const seconds = (Math.min(Math.max(fraction, 0), 1) * durationMs) / 1000;
      audio.currentTime = seconds;
    },
    [durationMs],
  );

  useEffect(() => {
    alive.current = true;
    const hide = () => {
      if (document.visibilityState === "hidden") pause();
    };
    document.addEventListener("visibilitychange", hide);
    return () => {
      alive.current = false;
      attempt.current += 1;
      document.removeEventListener("visibilitychange", hide);
      releasePlayback(voice.id);
      drop();
    };
  }, [drop, pause, voice.id]);

  return {
    phase,
    unplayable: false,
    positionMs: phase === "idle" || phase === "failed" ? 0 : positionMs,
    durationMs,
    toggle,
    seekTo,
  };
}
