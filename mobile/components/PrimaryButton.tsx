import { ActivityIndicator, Pressable, StyleSheet, Text } from "react-native";

import { control, font, radius, type, type ThemeColors } from "@/constants/theme";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";

type Variant = "primary" | "secondary" | "danger";

type Props = {
  title: string;
  onPress: () => void;
  loading?: boolean;
  disabled?: boolean;
  variant?: Variant;
};

export function PrimaryButton({ title, onPress, loading, disabled, variant = "primary" }: Props) {
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);
  const isDisabled = disabled || loading;
  const textColor = TEXT_COLOR[variant](colors);

  return (
    <Pressable
      onPress={onPress}
      disabled={isDisabled}
      accessibilityRole="button"
      accessibilityState={{ disabled: !!isDisabled, busy: !!loading }}
      style={({ pressed }) => [
        styles.btn,
        styles[variant],
        pressed && (variant === "primary" ? styles.primaryPressed : styles.pressed),
        isDisabled && styles.disabled,
      ]}
    >
      {loading ? (
        <ActivityIndicator color={textColor} />
      ) : (
        <Text style={[styles.text, { color: textColor }]}>{title}</Text>
      )}
    </Pressable>
  );
}

const TEXT_COLOR: Record<Variant, (colors: ThemeColors) => string> = {
  primary: (colors) => colors.onAccent,
  secondary: (colors) => colors.text,
  danger: (colors) => colors.onDanger,
};

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    btn: {
      minHeight: control.button,
      borderRadius: radius.button,
      paddingHorizontal: 20,
      alignItems: "center",
      justifyContent: "center",
    },
    primary: { backgroundColor: colors.accent },
    secondary: { backgroundColor: colors.field },
    danger: { backgroundColor: colors.dangerFill },
    primaryPressed: { backgroundColor: colors.accentPressed },
    pressed: { opacity: 0.8 },
    disabled: { opacity: 0.45 },
    text: { fontSize: type.body, fontFamily: font.extraBold },
  });
