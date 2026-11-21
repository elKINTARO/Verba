import type { ReactNode } from "react";
import { StyleSheet, Text, View } from "react-native";

import { Icon } from "@/components/Icon";
import type { IconName } from "@/constants/icons.generated";
import { font, radius, spacing, tile, type, type ThemeColors } from "@/constants/theme";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";

type Props = {
  icon?: IconName;
  mark?: ReactNode;
  title: string;
  subtitle?: string;
  tone?: "default" | "danger";
  // "start" is the onboarding look: a big title against the start edge, the
  // way a form opens, rather than a centred card.
  align?: "center" | "start";
};

export function IconHero({ icon, mark, title, subtitle, tone = "default", align = "center" }: Props) {
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);
  const danger = tone === "danger";
  const start = align === "start";

  return (
    <View style={[styles.wrap, start && styles.wrapStart]}>
      <View testID="icon-hero-tile" style={[styles.tile, danger && styles.tileDanger]}>
        {mark ?? (icon ? (
          <Icon name={icon} size={tile.heroIcon} color={danger ? colors.dangerFill : colors.accent} />
        ) : null)}
      </View>
      <Text accessibilityRole="header" style={[styles.title, start && styles.titleStart]}>
        {title}
      </Text>
      {subtitle ? (
        <Text testID="icon-hero-subtitle" style={[styles.subtitle, start && styles.subtitleStart]}>
          {subtitle}
        </Text>
      ) : null}
    </View>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    wrap: { alignItems: "center", paddingHorizontal: spacing.md, marginBottom: spacing.lg },
    tile: {
      width: tile.hero,
      height: tile.hero,
      borderRadius: radius.hero,
      backgroundColor: colors.accentSoft,
      alignItems: "center",
      justifyContent: "center",
      marginBottom: spacing.sm,
    },
    tileDanger: { backgroundColor: colors.dangerSoft },
    wrapStart: { alignItems: "flex-start", paddingHorizontal: 0 },
    titleStart: { fontSize: type.screen, textAlign: "left" },
    subtitleStart: { fontSize: type.body, textAlign: "left" },
    title: {
      fontSize: type.entry,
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
