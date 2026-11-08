import { Pressable, StyleSheet, Text } from "react-native";

import { control, font, radius, spacing, type, type ThemeColors } from "@/constants/theme";
import { useThemedStyles } from "@/hooks/useTheme";

type Props = { label: string; selected?: boolean; flag?: string; onPress: () => void; testID?: string };

export function Chip({ label, selected = false, flag, onPress, testID }: Props) {
  const styles = useThemedStyles(makeStyles);
  return (
    <Pressable
      onPress={onPress}
      accessibilityRole="button"
      accessibilityState={{ selected }}
      style={[styles.chip, selected && styles.chipSelected]}
      testID={testID}
    >
      <Text style={[styles.text, selected && styles.textSelected]}>
        {flag ? `${flag} ${label}` : label}
      </Text>
    </Pressable>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    chip: {
      minHeight: control.chip,
      paddingHorizontal: spacing.md,
      borderRadius: radius.pill,
      backgroundColor: colors.surface,
      alignItems: "center",
      justifyContent: "center",
    },
    chipSelected: { backgroundColor: colors.accent },
    text: { fontSize: type.caption, fontFamily: font.extraBold, color: colors.text },
    textSelected: { color: colors.onAccent },
  });
