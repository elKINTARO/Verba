import { useRef, useState } from "react";
import { Keyboard, Platform, Pressable, StyleSheet, Text, TextInput, View } from "react-native";

import { control, font, radius, spacing, type, type ThemeColors } from "@/constants/theme";
import { useThemedStyles } from "@/hooks/useTheme";

const CARET = 2;
const CARET_HEIGHT = 28;

// One digit per cell, drawn over a single real field. The field takes the
// typing, the paste and the OS one-time-code autofill, so none of it has to be
// stitched together from six inputs.
export function CodeInput({
  value,
  onChange,
  onComplete,
  length = 6,
  invalid = false,
  accepted = false,
  autoFocus = false,
  accessibilityLabel,
}: {
  value: string;
  onChange: (code: string) => void;
  onComplete?: (code: string) => void;
  length?: number;
  invalid?: boolean;
  accepted?: boolean;
  autoFocus?: boolean;
  accessibilityLabel?: string;
}) {
  const [focused, setFocused] = useState(false);
  const input = useRef<TextInput>(null);
  const styles = useThemedStyles(makeStyles);
  const cells = Array.from({ length }, (_, index) => value[index] ?? "");
  const current = Math.min(value.length, length - 1);

  return (
    <Pressable style={styles.row} onPress={() => input.current?.focus()} accessible={false}>
      {cells.map((digit, index) => {
        const active = focused && index === current && !accepted;
        return (
          <View
            key={index}
            testID={`code-cell-${index}`}
            style={[
              styles.cell,
              active && styles.active,
              invalid && styles.invalid,
              accepted && styles.accepted,
            ]}
          >
            {digit ? (
              <Text style={styles.digit}>{digit}</Text>
            ) : active ? (
              <View style={styles.caret} />
            ) : null}
          </View>
        );
      })}
      <TextInput
        ref={input}
        testID="code-input"
        style={styles.input}
        value={value}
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
        caretHidden
        accessibilityLabel={accessibilityLabel}
        autoComplete={Platform.OS === "android" ? "sms-otp" : "one-time-code"}
        textContentType="oneTimeCode"
      />
    </Pressable>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    row: { flexDirection: "row", direction: "ltr", gap: spacing.sm },
    cell: {
      flex: 1,
      height: control.codeCell,
      borderRadius: radius.entry,
      borderWidth: 2,
      borderColor: "transparent",
      backgroundColor: colors.field,
      alignItems: "center",
      justifyContent: "center",
    },
    active: { backgroundColor: colors.surface, borderColor: colors.lensSky },
    invalid: { borderColor: colors.danger },
    accepted: { backgroundColor: colors.accentSoft, borderColor: colors.lensSky },
    digit: { fontSize: type.screen, fontFamily: font.extraBold, color: colors.text },
    caret: { width: CARET, height: CARET_HEIGHT, backgroundColor: colors.text },
    // Covers the cells so a tap anywhere lands in it, but draws nothing itself.
    input: {
      ...StyleSheet.absoluteFill,
      opacity: 0.011,
      color: "transparent",
      fontSize: type.body,
      outlineWidth: 0,
    },
  });
