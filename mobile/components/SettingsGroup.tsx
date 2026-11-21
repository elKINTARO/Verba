import { Children, type ReactNode } from "react";
import { StyleSheet, View } from "react-native";

import { radius, spacing, type ThemeColors } from "@/constants/theme";
import { useThemedStyles } from "@/hooks/useTheme";

export function SettingsGroup({ children, flat = false }: { children: ReactNode; flat?: boolean }) {
  const styles = useThemedStyles(makeStyles);
  const rows = Children.toArray(children);
  return (
    <View style={[styles.group, flat && styles.flat]} testID="settings-group">
      {rows.map((row, index) => (
        <View key={index}>
          {index > 0 ? <View style={[styles.divider, flat && styles.flatDivider]} testID="settings-divider" /> : null}
          {row}
        </View>
      ))}
    </View>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    group: {
      backgroundColor: colors.surface,
      borderRadius: radius.card,
      borderWidth: StyleSheet.hairlineWidth,
      borderColor: colors.hairline,
      overflow: "hidden",
    },
    flat: { backgroundColor: "transparent", borderRadius: 0, borderWidth: 0 },
    flatDivider: { marginHorizontal: 0 },
    divider: {
      height: StyleSheet.hairlineWidth,
      backgroundColor: colors.hairline,
      marginHorizontal: spacing.md,
    },
  });
