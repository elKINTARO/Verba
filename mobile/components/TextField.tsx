import { useState } from "react";
import { StyleSheet, Text, TextInput, type TextInputProps, View } from "react-native";

import { control, font, radius, spacing, type, type ThemeColors } from "@/constants/theme";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";
import { RTL_LAYOUT } from "@/services/layoutDirection";

type Props = TextInputProps & { label: string; error?: boolean };

export function TextField({ label, error = false, style, onFocus, onBlur, ...props }: Props) {
  const [focused, setFocused] = useState(false);
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);
  return (
    <View style={styles.wrap}>
      <Text style={[styles.label, !RTL_LAYOUT && styles.labelCaps]}>{label}</Text>
      <TextInput
        style={[styles.input, focused && styles.focused, error && styles.error, style]}
        placeholderTextColor={colors.textMuted}
        onFocus={(event) => {
          setFocused(true);
          onFocus?.(event);
        }}
        onBlur={(event) => {
          setFocused(false);
          onBlur?.(event);
        }}
        {...props}
      />
    </View>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    wrap: { marginBottom: spacing.md },
    label: {
      fontSize: type.caption,
      fontFamily: font.bold,
      color: colors.textSecondary,
      marginBottom: spacing.sm,
    },
    labelCaps: {},
    input: {
      minHeight: control.entry,
      paddingHorizontal: spacing.md,
      paddingVertical: spacing.sm + spacing.xs,
      borderRadius: radius.entry,
      borderWidth: 2,
      borderColor: "transparent",
      backgroundColor: colors.field,
      fontSize: type.body,
      fontFamily: font.bold,
      color: colors.text,
      outlineWidth: 0,
    },
    focused: { borderColor: colors.lensSky, backgroundColor: colors.surface },
    error: { borderColor: colors.danger },
  });
