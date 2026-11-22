import { LinearGradient } from "expo-linear-gradient";
import { Pressable, StyleSheet, Text, View } from "react-native";
import Svg, { Circle } from "react-native-svg";

import { Avatar } from "@/components/Avatar";
import { Icon } from "@/components/Icon";
import { avatar, control, radius, spacing, type, type ThemeColors, font } from "@/constants/theme";
import { useGoBack } from "@/hooks/useGoBack";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";
import { useT } from "@/i18n/useT";
import { BACK_ICON, MIRROR_ICONS } from "@/services/layoutDirection";

export function ChatHeader({
  title,
  translatedFrom,
  readingLanguage,
  typing = null,
  online = false,
  onOpenProfile,
  memberCount = null,
  onBack,
  avatarPreset,
}: {
  title: string;
  translatedFrom?: string;
  readingLanguage?: string;
  typing?: string | null;
  online?: boolean;
  onOpenProfile?: () => void;
  memberCount?: number | null;
  onBack?: () => void;
  avatarPreset?: number;
}) {
  const goBack = useGoBack();
  const t = useT();
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);

  const pairLabel = [translatedFrom, readingLanguage]
    .filter((code): code is string => !!code)
    .map((code) => code.toUpperCase())
    .join(" → ");

  return (
    <View style={styles.header}>
      <Pressable
        testID="screen-back"
        onPress={onBack ?? goBack}
        hitSlop={12}
        accessibilityRole="button"
        accessibilityLabel={t("action_back")}
        style={styles.back}
      >
        <Icon name={BACK_ICON} size={26} color={colors.text} mirror={MIRROR_ICONS} />
      </Pressable>

      <Pressable
        testID="chat-header-person"
        onPress={onOpenProfile}
        disabled={!onOpenProfile}
        accessibilityRole={onOpenProfile ? "button" : undefined}
        accessibilityLabel={onOpenProfile ? title : undefined}
        style={({ pressed }) => [styles.person, pressed && onOpenProfile && styles.pressed]}
      >
        <View>
          <Avatar
            name={title}
            size={avatar.compact}
            ring={memberCount === null && online}
            presence={memberCount === null && online}
            preset={avatarPreset}
          />
          {memberCount === null && !online ? (
            <View
              testID="presence-offline"
              style={[styles.presenceDot, { backgroundColor: colors.textMuted }]}
            />
          ) : null}
        </View>

        <View style={styles.middle}>
          <View style={styles.titleRow}>
            <Text style={styles.title} numberOfLines={1}>
              {title}
            </Text>
            {onOpenProfile ? <Icon name="chevron-down" size={16} color={colors.textSecondary} /> : null}
          </View>
          {typing ? (
            <Text testID="header-typing" style={styles.typing} numberOfLines={1}>
              {typing}
            </Text>
          ) : memberCount !== null ? (
            <Text testID="member-count" style={styles.subtitle} numberOfLines={1}>
              {t("group_member_count").replace("{n}", String(memberCount))}
            </Text>
          ) : null}
        </View>
      </Pressable>

      {translatedFrom && readingLanguage && !typing ? (
        <View
          testID="translation-pair"
          style={styles.pair}
          accessible
          accessibilityLabel={`${t("translation_label")} ${pairLabel}`}
        >
          <Svg width={20} height={14} viewBox="0 0 24 16">
            <Circle cx={8} cy={8} r={7} fill={colors.lensSky} />
            <Circle cx={16} cy={8} r={7} fill={colors.lensSand} fillOpacity={0.85} />
          </Svg>
          <Text style={styles.pairText}>{pairLabel}</Text>
        </View>
      ) : null}

      <LinearGradient
        pointerEvents="none"
        colors={["transparent", colors.logoSky, colors.logoMid, "transparent"]}
        locations={[0, 0.3, 0.7, 1]}
        start={{ x: 0, y: 0 }}
        end={{ x: 1, y: 0 }}
        style={styles.lensLine}
      />
    </View>
  );
}

const makeStyles = (colors: ThemeColors) => StyleSheet.create({
  header: {
    flexDirection: "row",
    alignItems: "center",
    gap: spacing.sm,
    paddingHorizontal: spacing.sm,
    paddingTop: spacing.sm,
    paddingBottom: spacing.sm,
    backgroundColor: colors.surface,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: colors.border,
  },
  back: { paddingHorizontal: 2 },
  pair: {
    flexDirection: "row",
    alignItems: "center",
    gap: spacing.xs + 2,
    minHeight: control.chip,
    paddingHorizontal: spacing.sm + spacing.xs,
    borderRadius: radius.pill,
    backgroundColor: colors.chip,
  },
  pairText: { fontSize: type.micro, fontFamily: font.extraBold, color: colors.text },
  lensLine: { position: "absolute", start: 0, end: 0, bottom: 0, height: 2 },
  person: { flex: 1, minWidth: 0, flexDirection: "row", alignItems: "center", gap: spacing.sm },
  pressed: { opacity: 0.6 },
  middle: { flex: 1, minWidth: 0, justifyContent: "center" },
  titleRow: { flexDirection: "row", alignItems: "center", gap: 4 },
  title: { flexShrink: 1, fontSize: type.body, fontFamily: font.extraBold, color: colors.text },
  subtitleRow: { flexDirection: "row", alignItems: "center", gap: 4, marginTop: 2 },
  subtitle: { fontSize: type.micro, color: colors.textSecondary, flexShrink: 1, letterSpacing: 0.2 },
  typing: { fontSize: type.micro, color: colors.accent, marginTop: 2, letterSpacing: 0.2 },
  presenceDot: {
    position: "absolute",
    bottom: -1,
    end: -1,
    width: 12,
    height: 12,
    borderRadius: 6,
    borderWidth: 2,
    borderColor: colors.surface,
  },
});
