import { useState } from "react";
import { Keyboard, Platform, StyleSheet, TextInput } from "react-native";

import { control, font, radius, spacing, type, type ThemeColors } from "@/constants/theme";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";

export function CodeInput({
  value,
  onChange,
  onComplete,
  length = 6,
  placeholder,
  invalid = false,
  accepted = false,
  autoFocus = false,
}: {
  value: string;
  onChange: (code: string) => void;
  onComplete?: (code: string) => void;
  length?: number;
  placeholder?: string;
  invalid?: boolean;
  accepted?: boolean;
  autoFocus?: boolean;
}) {
  const [focused, setFocused] = useState(false);
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);

  return (
    <TextInput
      testID="code-input"
      style={[
        styles.input,
        value !== "" && styles.digits,
        focused && styles.focused,
        invalid && styles.invalid,
        accepted && styles.accepted,
      ]}
      value={value}
      placeholder={placeholder}
      placeholderTextColor={colors.textMuted}
      onChangeText={(text) => {
        const next = text.replace(/\D/g, "").slice(0, length);
        onChange(next);
        if (next.length === length && value.length < length) {
          Keyboard.dismiss();
          onComplete?.(next);
        }
      }}
      onFocus={() => setFocused(true)}
      onBlur={() => setFocused(false)}
      keyboardType="number-pad"
      autoFocus={autoFocus}
      maxLength={length}
      autoComplete={Platform.OS === "android" ? "sms-otp" : "one-time-code"}
      textContentType="oneTimeCode"
    />
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    input: {
      direction: "ltr",
      minHeight: control.field,
      paddingHorizontal: spacing.md,
      borderRadius: radius.field,
      borderWidth: 1.5,
      borderColor: "transparent",
      backgroundColor: colors.field,
      fontSize: type.body,
      fontFamily: font.bold,
      color: colors.text,
    },
    digits: { letterSpacing: 2 },
    focused: { borderColor: colors.accent },
    invalid: { borderColor: colors.danger },
    accepted: { borderColor: colors.accent, backgroundColor: colors.accentSoft },
  });
