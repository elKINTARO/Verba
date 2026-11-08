import Ionicons from "@expo/vector-icons/Ionicons";
import { Image, Pressable, StyleSheet, Text, View } from "react-native";

import { radius, spacing, type, type ThemeColors, font } from "@/constants/theme";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";
import { useT } from "@/i18n/useT";
import type { PickedFile } from "@/services/attachments";

export function AttachmentDraft({
  file,
  progress,
  ready,
  error,
  onRetry,
  onCancel,
}: {
  file: PickedFile;
  progress: number;
  ready: boolean;
  error: string | null;
  onRetry?: () => void;
  onCancel: () => void;
}) {
  const t = useT();
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);
  const isImage = file.mimeType.startsWith("image/");

  return (
    <View testID="attachment-draft" style={styles.draft}>
      {isImage ? (
        <Image source={{ uri: file.uri }} style={styles.thumb} />
      ) : (
        <View style={styles.icon}>
          <Ionicons name="document-outline" size={20} color={colors.textSecondary} />
        </View>
      )}

      <View style={styles.body}>
        <Text style={styles.name} numberOfLines={1}>
          {file.name}
        </Text>
        {error ? (
          <View style={styles.errorRow}>
            <Text style={styles.failed}>{error}</Text>
            {onRetry ? (
              <Pressable testID="retry-upload" onPress={onRetry} hitSlop={8}>
                <Text style={styles.retry}>{t("action_retry")}</Text>
              </Pressable>
            ) : null}
          </View>
        ) : ready ? null : (
          <>
            <Text style={styles.status}>{t("attach_uploading")}</Text>
            <View style={styles.track}>
              <View
                testID="attachment-progress"
                style={[styles.bar, { width: `${Math.round(progress * 100)}%` }]}
              />
            </View>
          </>
        )}
      </View>

      <Pressable
        testID="cancel-attachment"
        onPress={onCancel}
        hitSlop={10}
        accessibilityLabel={t("action_cancel")}
      >
        <Ionicons name="close" size={20} color={colors.textMuted} />
      </Pressable>
    </View>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    draft: {
      flexDirection: "row",
      alignItems: "center",
      gap: spacing.sm,
      paddingBottom: spacing.sm,
    },
    thumb: { width: 40, height: 40, borderRadius: spacing.sm, backgroundColor: colors.field },
    icon: {
      width: 40,
      height: 40,
      borderRadius: spacing.sm,
      backgroundColor: colors.field,
      alignItems: "center",
      justifyContent: "center",
    },
    body: { flex: 1, minWidth: 0, gap: 2 },
    name: { fontSize: type.caption, color: colors.text },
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
    bar: { height: 3, borderRadius: radius.pill, backgroundColor: colors.accent },
  });
