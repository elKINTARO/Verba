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
      fontSize: type.micro,
      fontFamily: font.extraBold,
      color: colors.textMuted,
      marginBottom: spacing.sm,
    },
    labelCaps: { letterSpacing: 1.1, textTransform: "uppercase" },
    input: {
      minHeight: control.field,
      paddingHorizontal: spacing.md,
      paddingVertical: spacing.sm + spacing.xs,
      borderRadius: radius.field,
      borderWidth: 1.5,
      borderColor: "transparent",
      backgroundColor: colors.field,
      fontSize: type.body,
      fontFamily: font.regular,
      color: colors.text,
    },
    focused: { borderColor: colors.accent },
    error: { borderColor: colors.danger },
  });
