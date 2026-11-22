import { LinearGradient } from "expo-linear-gradient";
import { ActivityIndicator, Pressable, StyleSheet, Text } from "react-native";

import { control, font, radius, spacing, type, type ThemeColors } from "@/constants/theme";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";

// "lens" is the sky pill for the one step that opens the app: start, finish.
type Variant = "primary" | "secondary" | "danger" | "lens";

type Props = {
  title: string;
  onPress: () => void;
  loading?: boolean;
  disabled?: boolean;
  variant?: Variant;
  testID?: string;
};

export function PrimaryButton({ title, onPress, loading, disabled, variant = "primary", testID }: Props) {
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);
  const isDisabled = disabled || loading;
  // A button that cannot be pressed yet goes flat sand, so it reads as waiting
  // rather than as a faded version of itself.
  const resting = disabled && !loading;
  const textColor = resting ? colors.textSecondary : TEXT_COLOR[variant](colors);
  const gradient = resting ? null : GRADIENT[variant]?.(colors);

  return (
    <Pressable
      onPress={onPress}
      disabled={isDisabled}
      testID={testID}
      accessibilityRole="button"
      accessibilityState={{ disabled: !!isDisabled, busy: !!loading }}
      style={({ pressed }) => [
        styles.btn,
        styles[variant],
        pressed && styles.pressed,
        resting && styles.resting,
      ]}
    >
      {gradient ? (
        <LinearGradient
          colors={gradient}
          start={{ x: 0, y: 0 }}
          end={{ x: 1, y: 1 }}
          style={styles.gradient}
          pointerEvents="none"
        />
      ) : null}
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
  lens: (colors) => colors.onLens,
};

const GRADIENT: Partial<Record<Variant, (colors: ThemeColors) => [string, string, ...string[]]>> = {
  primary: (colors) => [colors.accentFrom, colors.accent],
  lens: (colors) => [colors.lensSkyLight, colors.lensSky],
};

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    btn: {
      minHeight: control.button,
      borderRadius: radius.button,
      paddingHorizontal: spacing.md,
      alignItems: "center",
      justifyContent: "center",
      overflow: "hidden",
      zIndex: 0,
    },
    gradient: { ...StyleSheet.absoluteFill, zIndex: -1 },
    primary: { backgroundColor: colors.accent },
    secondary: { backgroundColor: colors.field },
    danger: { backgroundColor: colors.dangerFill },
    lens: { backgroundColor: colors.lensSky },
    pressed: { opacity: 0.85, transform: [{ scale: 0.98 }] },
    resting: { backgroundColor: colors.field },
    text: { fontSize: type.body, fontFamily: font.extraBold },
  });
