import Ionicons from "@expo/vector-icons/Ionicons";
import { Pressable, StyleSheet, Text, View } from "react-native";

import { radius, spacing, type, type ThemeColors, font } from "@/constants/theme";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";
import { useT } from "@/i18n/useT";
import { clock } from "@/services/clock";

export function VoiceRecordBar({
  elapsedMs,
  uploading,
  onCancel,
  onSend,
}: {
  elapsedMs: number;
  uploading: { progress: number; error: string | null; onRetry?: () => void } | null;
  onCancel: () => void;
  onSend: () => void;
}) {
  const t = useT();
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);

  return (
    <View testID="voice-bar" style={styles.bar}>
      <Pressable
        testID="voice-cancel"
        onPress={onCancel}
        accessibilityLabel={t("action_cancel")}
        hitSlop={8}
        style={styles.round}
      >
        <Ionicons name={uploading ? "close" : "trash-outline"} size={22} color={colors.danger} />
      </Pressable>

      {uploading ? (
        <View style={styles.body}>
          {uploading.error ? (
            <View style={styles.errorRow}>
              <Text testID="voice-error" style={styles.failed}>
                {uploading.error}
              </Text>
              {uploading.onRetry ? (
                <Pressable testID="voice-retry" onPress={uploading.onRetry} hitSlop={8}>
                  <Text style={styles.retry}>{t("action_retry")}</Text>
                </Pressable>
              ) : null}
            </View>
          ) : (
            <>
              <Text style={styles.status}>{t("attach_uploading")}</Text>
              <View style={styles.track}>
                <View
                  testID="voice-progress"
                  style={[styles.fill, { width: `${Math.round(uploading.progress * 100)}%` }]}
                />
              </View>
            </>
          )}
        </View>
      ) : (
        <View style={styles.body}>
          <View style={styles.timerRow}>
            <View style={styles.dot} />
            <Text testID="voice-timer" style={styles.timer}>
              {clock(elapsedMs)}
            </Text>
          </View>
        </View>
      )}

      {uploading ? null : (
        <Pressable
          testID="voice-send"
          onPress={onSend}
          accessibilityLabel={t("voice_send")}
          style={[styles.round, styles.send]}
        >
          <Ionicons name="arrow-up" size={22} color={colors.onAccent} />
        </Pressable>
      )}
    </View>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    bar: { flexDirection: "row", alignItems: "center", gap: spacing.sm, minHeight: 44 },
    round: {
      width: 44,
      height: 44,
      flexShrink: 0,
      borderRadius: 22,
      alignItems: "center",
      justifyContent: "center",
    },
    send: { backgroundColor: colors.accent },
    body: { flex: 1, minWidth: 0, gap: 4 },
    timerRow: { flexDirection: "row", alignItems: "center", gap: spacing.sm },
    dot: { width: 10, height: 10, borderRadius: 5, backgroundColor: colors.danger },
    timer: {
      fontSize: type.body,
      color: colors.text,
      fontVariant: ["tabular-nums"],
      direction: "ltr",
    },
    status: { fontSize: type.caption, color: colors.textSecondary },
    errorRow: { flexDirection: "row", alignItems: "center", gap: spacing.sm },
    failed: { fontSize: type.caption, color: colors.danger, flexShrink: 1 },
    retry: { fontSize: type.caption, fontFamily: font.bold, color: colors.accent },
    track: {
      height: 3,
      borderRadius: radius.pill,
      backgroundColor: colors.field,
      overflow: "hidden",
    },
    fill: { height: 3, borderRadius: radius.pill, backgroundColor: colors.accent },
  });
