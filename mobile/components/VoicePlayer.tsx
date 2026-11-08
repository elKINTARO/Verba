import Ionicons from "@expo/vector-icons/Ionicons";
import { useState } from "react";
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from "react-native";

import { radius, spacing, type, type ThemeColors } from "@/constants/theme";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";
import { useVoicePlayer } from "@/hooks/useVoicePlayer";
import { useT } from "@/i18n/useT";
import { clock } from "@/services/clock";

type PressEvent = {
  nativeEvent: { locationX?: number; clientX?: number };
  currentTarget?: unknown;
};

export function pressedFraction(event: PressEvent, width: number): number | null {
  if (!(width > 0)) return null;
  const { locationX, clientX } = event.nativeEvent;
  let x = locationX;
  if (typeof x !== "number" && typeof clientX === "number") {
    const box = (event.currentTarget as { getBoundingClientRect?: () => { left: number } })
      ?.getBoundingClientRect?.();
    if (box) x = clientX - box.left;
  }
  if (typeof x !== "number" || !Number.isFinite(x)) return null;
  return Math.min(Math.max(x / width, 0), 1);
}

export function VoicePlayer({
  id,
  contentType,
  durationMs,
  own = false,
  onLongPress,
}: {
  id: string;
  contentType: string;
  durationMs: number;
  own?: boolean;
  onLongPress?: () => void;
}) {
  const t = useT();
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);
  const player = useVoicePlayer({ id, content_type: contentType }, durationMs);
  const [width, setWidth] = useState(0);
  const fraction = durationMs > 0 ? Math.min(player.positionMs / durationMs, 1) : 0;

  const icon =
    player.phase === "playing" ? "pause" : player.phase === "failed" && !player.unplayable ? "refresh" : "play";

  return (
    <View testID="voice-player" style={styles.player}>
      <Pressable
        testID="voice-play"
        onPress={() => void player.toggle()}
        onLongPress={onLongPress}
        delayLongPress={350}
        accessibilityRole="button"
        accessibilityState={{ busy: player.phase === "loading" }}
        accessibilityLabel={t(
          player.phase === "playing"
            ? "voice_pause"
            : player.phase === "failed" && !player.unplayable
              ? "action_retry"
              : "voice_play",
        )}
        style={styles.button}
      >
        {player.phase === "loading" ? (
          <ActivityIndicator
            testID="voice-loading"
            size="small"
            color={colors.onAccent}
          />
        ) : (
          <Ionicons name={icon} size={20} color={colors.onAccent} />
        )}
      </Pressable>

      <View style={styles.body}>
        <Pressable
          testID="voice-track"
          onLayout={(event) => setWidth(event.nativeEvent.layout.width)}
          onPress={(event) => {
            const fraction = pressedFraction(event, width);
            if (fraction !== null) player.seekTo(fraction);
          }}
          onLongPress={onLongPress}
          delayLongPress={350}
          accessibilityRole="adjustable"
          accessibilityLabel={`${clock(player.positionMs)} / ${clock(durationMs)}`}
          accessibilityValue={{ min: 0, max: 100, now: Math.round(fraction * 100) }}
          accessibilityActions={[{ name: "increment" }, { name: "decrement" }]}
          onAccessibilityAction={(event) =>
            player.seekTo(Math.min(Math.max(fraction + (event.nativeEvent.actionName === "increment" ? 0.1 : -0.1), 0), 1))
          }
          hitSlop={{ top: 10, bottom: 10 }}
          style={[styles.track, own && styles.trackOwn]}
        >
          <View
            testID="voice-fill"
            style={[
              styles.fill,
              own && styles.fillOwn,
              { width: `${Math.round(fraction * 100)}%` },
            ]}
          />
        </Pressable>
        {player.phase === "failed" ? (
          <Text testID="voice-play-failed" style={[styles.failed, own && styles.timeOwn]}>
            {t(player.unplayable ? "voice_play_unsupported" : "voice_play_failed")}
          </Text>
        ) : (
          <Text testID="voice-time" style={[styles.time, own && styles.timeOwn]}>
            {`${clock(player.positionMs)} / ${clock(durationMs)}`}
          </Text>
        )}
      </View>
    </View>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    player: { flexDirection: "row", alignItems: "center", gap: spacing.sm, minWidth: 200 },
    button: {
      width: 40,
      height: 40,
      flexShrink: 0,
      borderRadius: 20,
      backgroundColor: colors.accent,
      alignItems: "center",
      justifyContent: "center",
    },
    trackOwn: { backgroundColor: colors.onBubbleOwn, opacity: 0.45 },
    fillOwn: { backgroundColor: colors.accent },
    timeOwn: { color: colors.onBubbleOwn },
    body: { flex: 1, minWidth: 0, gap: 4 },
    track: {
      height: 4,
      borderRadius: radius.pill,
      backgroundColor: colors.field,
      overflow: "hidden",
      direction: "ltr",
    },
    fill: { height: 4, borderRadius: radius.pill, backgroundColor: colors.accent },
    time: {
      fontSize: type.caption,
      color: colors.textSecondary,
      fontVariant: ["tabular-nums"],
      direction: "ltr",
    },
    failed: { fontSize: type.caption, color: colors.danger },
  });
