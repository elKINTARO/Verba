import { LinearGradient } from "expo-linear-gradient";
import { Pressable, StyleSheet, Text, View } from "react-native";

import { Icon } from "@/components/Icon";
import type { IconName } from "@/constants/icons.generated";
import { control, font, radius, spacing, tile, type, type ThemeColors } from "@/constants/theme";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";
import { useT } from "@/i18n/useT";
import type { Gender } from "@/types/user";

const OPTIONS = [
  { value: "male", label: "gender_male", hint: "gender_male_hint", icon: "gender-male" },
  { value: "female", label: "gender_female", hint: "gender_female_hint", icon: "gender-female" },
  { value: "unspecified", label: "gender_unspecified", hint: "gender_unspecified_hint", icon: "minus" },
] as const satisfies readonly { value: Gender; label: string; hint: string; icon: IconName }[];

// The sign-up's version of the gender choice: three large cards, each showing
// what it does to a sentence, the chosen one washed in sky.
export function GenderCards({
  value,
  onChange,
  disabled = false,
}: {
  value: Gender | null | undefined;
  onChange: (gender: Gender) => void;
  disabled?: boolean;
}) {
  const t = useT();
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);

  return (
    <View style={styles.list} accessibilityRole="radiogroup">
      {OPTIONS.map((option) => {
        const selected = option.value === value;
        return (
          <Pressable
            key={option.value}
            testID={`gender-${option.value}`}
            accessibilityRole="radio"
            accessibilityState={{ selected }}
            onPress={() => {
              if (!disabled) onChange(option.value);
            }}
            style={[styles.card, selected && styles.cardOn]}
          >
            {selected ? (
              <LinearGradient
                colors={[colors.selectFrom, colors.selectTo]}
                start={{ x: 0, y: 0 }}
                end={{ x: 1, y: 0 }}
                style={styles.fill}
                pointerEvents="none"
              />
            ) : null}
            <View style={styles.tile}>
              <LinearGradient
                colors={[colors.surface, selected ? colors.lensSkyLight : colors.lensSandLight]}
                start={{ x: 0, y: 0 }}
                end={{ x: 1, y: 1 }}
                style={styles.fill}
              />
              <Icon name={option.icon} size={tile.flatRowIcon} color={colors.text} />
            </View>
            <View style={styles.text}>
              <Text style={styles.label}>{t(option.label)}</Text>
              <Text style={styles.hint}>{t(option.hint)}</Text>
            </View>
            {selected ? (
              <View style={styles.checked}>
                <Icon name="check" size={16} color={colors.onAccent} />
              </View>
            ) : (
              <View style={styles.unchecked} />
            )}
          </Pressable>
        );
      })}
    </View>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    list: { gap: spacing.sm + spacing.xs },
    card: {
      flexDirection: "row",
      alignItems: "center",
      gap: spacing.sm + spacing.xs,
      padding: spacing.md,
      borderRadius: radius.option,
      borderWidth: 2,
      borderColor: colors.hairline,
      backgroundColor: colors.field,
      overflow: "hidden",
      zIndex: 0,
    },
    cardOn: { borderColor: colors.lensSky, backgroundColor: colors.surface },
    fill: { ...StyleSheet.absoluteFill, zIndex: -1 },
    tile: {
      width: tile.flatRow,
      height: tile.flatRow,
      borderRadius: radius.optionTile,
      overflow: "hidden",
      alignItems: "center",
      justifyContent: "center",
      zIndex: 0,
    },
    text: { flex: 1 },
    label: { fontSize: type.body, fontFamily: font.extraBold, color: colors.text },
    hint: { fontSize: type.caption, fontFamily: font.regular, color: colors.textSecondary },
    checked: {
      width: control.check,
      height: control.check,
      borderRadius: control.check / 2,
      backgroundColor: colors.accent,
      alignItems: "center",
      justifyContent: "center",
    },
    unchecked: {
      width: control.check,
      height: control.check,
      borderRadius: control.check / 2,
      borderWidth: 2,
      borderColor: colors.ring,
    },
  });
