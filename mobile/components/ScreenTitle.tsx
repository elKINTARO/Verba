import Ionicons from "@expo/vector-icons/Ionicons";
import type { ReactNode } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { Icon } from "@/components/Icon";
import { font, layout, spacing, type, type ThemeColors } from "@/constants/theme";
import { useGoBack } from "@/hooks/useGoBack";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";
import { useT } from "@/i18n/useT";
import { MIRROR_ICONS } from "@/services/layoutDirection";

const BACK_ARROW_WIDTH = 24;

export function screenTopFor(safeAreaTop: number): number {
  return Math.max(safeAreaTop + layout.safeGap, layout.screenTop);
}

export function ScreenTitle({
  title,
  back = false,
  onClose,
  right,
}: {
  title?: string;
  back?: boolean;
  onClose?: () => void;
  right?: ReactNode;
}) {
  const insets = useSafeAreaInsets();
  const goBack = useGoBack();
  const t = useT();
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);

  return (
    <View testID="screen-title" style={[styles.bar, { paddingTop: screenTopFor(insets.top) }]}>
      {back || onClose ? (
        <Pressable
          testID={onClose ? "screen-close" : "screen-back"}
          onPress={onClose ?? goBack}
          hitSlop={12}
          accessibilityRole="button"
          accessibilityLabel={t(onClose ? "action_cancel" : "action_back")}
          style={({ pressed }) => [styles.back, pressed && styles.pressed]}
        >
          {onClose ? (
            <Ionicons name="close" size={26} color={colors.text} />
          ) : (
            <Icon name="back" size={BACK_ARROW_WIDTH} color={colors.text} mirror={MIRROR_ICONS} />
          )}
        </Pressable>
      ) : null}
      {title ? (
        <Text style={[styles.title, (back || onClose) && styles.compactTitle]} numberOfLines={1}>
          {title}
        </Text>
      ) : null}
      {right ? <View style={styles.right}>{right}</View> : null}
    </View>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    bar: {
      flexDirection: "row",
      alignItems: "center",
      gap: spacing.sm,
      paddingHorizontal: layout.gutter,
      paddingBottom: spacing.sm,
    },
    back: { minWidth: 24, minHeight: 24, alignItems: "center", justifyContent: "center" },
    pressed: { opacity: 0.6 },
    title: { flex: 1, minWidth: 0, fontSize: type.screen, fontFamily: font.extraBold, color: colors.text },
    compactTitle: { fontSize: type.entry },
    right: { flexDirection: "row", alignItems: "center", gap: spacing.sm },
  });
