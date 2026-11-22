import { LinearGradient } from "expo-linear-gradient";
import { Pressable, StyleSheet, Text, View } from "react-native";

import { control, font, radius, spacing, type, type ThemeColors } from "@/constants/theme";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";

type Option<K extends string> = { key: K; label: string };

// A few mutually exclusive views of the same screen, on one sand track; the
// chosen one lifts out in the sky lens.
export function Segmented<K extends string>({
  options,
  value,
  onChange,
  label,
  testIDPrefix,
}: {
  options: Option<K>[];
  value: K;
  onChange: (key: K) => void;
  label?: string;
  testIDPrefix: string;
}) {
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);
  return (
    <View style={styles.track} accessibilityRole="tablist" accessibilityLabel={label}>
      {options.map((option) => {
        const active = option.key === value;
        return (
          <Pressable
            key={option.key}
            testID={`${testIDPrefix}-${option.key}`}
            accessibilityRole="tab"
            accessibilityState={{ selected: active }}
            onPress={() => onChange(option.key)}
            style={styles.segment}
          >
            {active ? (
              <LinearGradient
                colors={[colors.lensSkyLight, colors.lensSky]}
                start={{ x: 0.3, y: 0 }}
                end={{ x: 0.7, y: 1 }}
                style={styles.lens}
              />
            ) : null}
            <Text style={active ? styles.textActive : styles.text} numberOfLines={1}>
              {option.label}
            </Text>
          </Pressable>
        );
      })}
    </View>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    track: {
      flexDirection: "row",
      padding: spacing.xs,
      borderRadius: radius.pill,
      backgroundColor: colors.field,
    },
    segment: {
      flex: 1,
      minHeight: control.chip + spacing.xs,
      borderRadius: radius.pill,
      alignItems: "center",
      justifyContent: "center",
      paddingHorizontal: spacing.sm,
      overflow: "hidden",
      zIndex: 0,
    },
    lens: { ...StyleSheet.absoluteFill, zIndex: -1 },
    text: { fontSize: type.caption, fontFamily: font.bold, color: colors.textSecondary },
    textActive: { fontSize: type.caption, fontFamily: font.extraBold, color: colors.onLens },
  });
