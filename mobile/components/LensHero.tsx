import type { ReactNode } from "react";
import { StyleSheet, Text, View } from "react-native";

import { font, radius, spacing, tile, type, type ThemeColors } from "@/constants/theme";
import { useThemedStyles } from "@/hooks/useTheme";

type Props = { mark: ReactNode; title: string; subtitle?: string };

export function LensHero({ mark, title, subtitle }: Props) {
  const styles = useThemedStyles(makeStyles);

  return (
    <View style={styles.wrap}>
      <View style={styles.lens}>
        <View
          testID="lens-sky"
          accessibilityElementsHidden
          importantForAccessibility="no-hide-descendants"
          style={[styles.circle, styles.sky]}
        />
        <View
          testID="lens-sand"
          accessibilityElementsHidden
          importantForAccessibility="no-hide-descendants"
          style={[styles.circle, styles.sand]}
        />
        <View style={styles.mark}>{mark}</View>
      </View>
      <Text accessibilityRole="header" style={styles.title}>
        {title}
      </Text>
      {subtitle ? (
        <Text testID="icon-hero-subtitle" style={styles.subtitle}>
          {subtitle}
        </Text>
      ) : null}
    </View>
  );
}

const CIRCLE = 112;
const OVERLAP = 40;

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    wrap: { alignItems: "center", paddingHorizontal: spacing.md, marginBottom: spacing.lg },
    lens: {
      width: CIRCLE * 2 - OVERLAP,
      height: CIRCLE,
      alignItems: "center",
      justifyContent: "center",
      marginBottom: spacing.md,
    },
    circle: { position: "absolute", width: CIRCLE, height: CIRCLE, borderRadius: CIRCLE / 2 },
    sky: { start: 0, backgroundColor: colors.lensSky, opacity: 0.6 },
    sand: { end: 0, backgroundColor: colors.lensSand, opacity: 0.6 },
    mark: {
      width: tile.hero + spacing.md,
      height: tile.hero + spacing.md,
      borderRadius: radius.hero,
      backgroundColor: colors.screen,
      alignItems: "center",
      justifyContent: "center",
    },
    title: {
      fontSize: type.screen,
      fontFamily: font.extraBold,
      color: colors.text,
      textAlign: "center",
    },
    subtitle: {
      fontSize: type.small,
      fontFamily: font.regular,
      color: colors.textSecondary,
      textAlign: "center",
      marginTop: spacing.sm,
    },
  });
