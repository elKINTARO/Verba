import { Pressable, StyleSheet, Text, View } from "react-native";

import { spacing, type, type ThemeColors, font } from "@/constants/theme";
import { useThemedStyles } from "@/hooks/useTheme";
import { useT } from "@/i18n/useT";

export function BlockedBar({
  name,
  onUnblock,
  busy = false,
  bottomInset = 0,
}: {
  name: string;
  onUnblock: () => void;
  busy?: boolean;
  bottomInset?: number;
}) {
  const t = useT();
  const styles = useThemedStyles(makeStyles);

  return (
    <View
      testID="blocked-bar"
      style={[styles.bar, { paddingBottom: spacing.sm + bottomInset }]}
    >
      <Text style={styles.text} numberOfLines={2}>
        {t("blocked_bar").replace("{name}", () => name)}
      </Text>
      <Text style={styles.text}>·</Text>
      <Pressable
        testID="blocked-bar-unblock"
        onPress={onUnblock}
        disabled={busy}
        hitSlop={8}
        accessibilityRole="button"
      >
        <Text style={[styles.action, busy && styles.busy]}>{t("action_unblock")}</Text>
      </Pressable>
    </View>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    bar: {
      flexDirection: "row",
      alignItems: "center",
      justifyContent: "center",
      flexWrap: "wrap",
      gap: spacing.sm,
      paddingHorizontal: spacing.md,
      paddingTop: spacing.sm,
      backgroundColor: colors.field,
    },
    text: { fontSize: type.body, color: colors.textSecondary },
    action: { fontSize: type.body, fontFamily: font.bold, color: colors.accent },
    busy: { opacity: 0.5 },
  });
