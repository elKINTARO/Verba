import type { ReactNode } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";

import { font, layout, spacing, type, type ThemeColors } from "@/constants/theme";
import { useThemedStyles } from "@/hooks/useTheme";

export type RowTone = "default" | "danger";

type Props = {
  label: string;
  hint?: string;
  tone?: RowTone;
  leading?: ReactNode;
  trailing?: ReactNode;
  onPress?: () => void;
  role?: "button" | "radio" | "checkbox" | "switch";
  selected?: boolean;
  testID?: string;
  flat?: boolean;
};

export function RowFrame({
  label,
  hint,
  tone = "default",
  leading,
  trailing,
  onPress,
  role,
  selected,
  testID,
  flat = false,
}: Props) {
  const styles = useThemedStyles(makeStyles);
  const content = (
    <>
      {leading}
      <View style={styles.rowMiddle}>
        <Text style={tone === "danger" ? styles.labelDanger : styles.label}>{label}</Text>
        {hint ? <Text style={styles.hint}>{hint}</Text> : null}
      </View>
      {trailing}
    </>
  );
  if (!onPress) {
    return (
      <View style={[styles.row, flat && styles.flat]} testID={testID}>
        {content}
      </View>
    );
  }
  return (
    <Pressable
      onPress={onPress}
      accessibilityRole={role}
      accessibilityState={selected === undefined ? undefined : role === "radio" ? { selected } : { checked: selected }}
      style={[styles.row, flat && styles.flat]}
      testID={testID}
    >
      {content}
    </Pressable>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    row: {
      flexDirection: "row",
      alignItems: "center",
      gap: spacing.md,
      paddingHorizontal: spacing.md,
      paddingVertical: layout.cardRow,
    },
    flat: { minHeight: 64, paddingVertical: spacing.sm + 2, paddingHorizontal: layout.gutter },
    rowMiddle: { flex: 1, minWidth: 0 },
    label: { fontSize: type.body, fontFamily: font.bold, color: colors.text },
    labelDanger: { fontSize: type.body, fontFamily: font.bold, color: colors.danger },
    hint: {
      fontSize: type.caption,
      fontFamily: font.regular,
      color: colors.textSecondary,
      marginTop: 2,
    },
  });
