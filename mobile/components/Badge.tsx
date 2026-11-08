import { StyleSheet, Text, View } from "react-native";

import { control, font, spacing, type, type ThemeColors } from "@/constants/theme";
import { useThemedStyles } from "@/hooks/useTheme";

const MAX_COUNT = 99;

export function Badge({ count }: { count: number }) {
  const styles = useThemedStyles(makeStyles);
  if (count <= 0) return null;
  return (
    <View style={styles.pill} testID="badge">
      <Text style={styles.text}>{count > MAX_COUNT ? `${MAX_COUNT}+` : count}</Text>
    </View>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    pill: {
      minWidth: control.badge,
      height: control.badge,
      paddingHorizontal: spacing.xs + 2,
      borderRadius: control.badge / 2,
      backgroundColor: colors.accent,
      borderWidth: 2,
      borderColor: colors.screen,
      alignItems: "center",
      justifyContent: "center",
    },
    text: { fontSize: type.micro, fontFamily: font.extraBold, color: colors.onAccent },
  });
