import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";

import { Avatar } from "@/components/Avatar";
import { ScreenTitle } from "@/components/ScreenTitle";
import { SettingsGroup } from "@/components/SettingsGroup";
import { avatar, layout, radius, spacing, type, type ThemeColors, font } from "@/constants/theme";
import { useBlockedUsers, useUnblockUser } from "@/hooks/useBlocks";
import { useAliases } from "@/hooks/useContacts";
import { useThemedStyles } from "@/hooks/useTheme";
import { useT } from "@/i18n/useT";
import { apiErrorText } from "@/services/api";
import { RTL_LAYOUT } from "@/services/layoutDirection";

export default function BlockedScreen() {
  const t = useT();
  const styles = useThemedStyles(makeStyles);
  const blocked = useBlockedUsers();
  const unblock = useUnblockUser();
  const aliases = useAliases();

  const error =
    apiErrorText(blocked.error, t, "error_action_failed") ??
    apiErrorText(unblock.error, t, "error_action_failed");

  return (
    <View style={styles.screen}>
      <ScreenTitle title={t("blocked_title")} back />
      <ScrollView contentContainerStyle={styles.container}>
        {error ? (
          <Text testID="blocked-error" style={styles.error}>
            {error}
          </Text>
        ) : null}

        {blocked.isLoading ? <ActivityIndicator /> : null}

        {blocked.data?.length === 0 ? (
          <Text testID="blocked-empty" style={[styles.muted, styles.centered]}>
            {t("blocked_empty")}
          </Text>
        ) : null}

        {blocked.data?.length ? (
          <>
            <Text style={styles.muted}>{t("blocked_note")}</Text>
            <Text style={[styles.count, !RTL_LAYOUT && styles.countCaps]}>
              {t("blocked_count").replace("{count}", String(blocked.data.length))}
            </Text>
            <SettingsGroup>
              {blocked.data.map((person) => {
                const shown = aliases.get(person.id) ?? person.display_name;
                return (
                  <View key={person.id} testID={`blocked-row-${person.id}`} style={styles.row}>
                    <Avatar name={shown} size={avatar.row} preset={person.avatar_preset ?? undefined} />
                    <Text style={styles.name} numberOfLines={1}>
                      {shown}
                    </Text>
                    <Pressable
                      testID={`unblock-${person.id}`}
                      onPress={() => unblock.mutate(person.id)}
                      disabled={unblock.isPending}
                      hitSlop={8}
                      accessibilityRole="button"
                      accessibilityLabel={`${t("action_unblock")}: ${shown}`}
                      style={styles.chip}
                    >
                      <Text style={styles.action}>{t("action_unblock")}</Text>
                    </Pressable>
                  </View>
                );
              })}
            </SettingsGroup>
          </>
        ) : null}
      </ScrollView>
    </View>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    screen: { flex: 1, backgroundColor: colors.screen },
    container: { padding: spacing.md, gap: spacing.md, flexGrow: 1 },
    muted: { fontSize: type.caption, color: colors.textSecondary },
    centered: { textAlign: "center", fontSize: type.body },
    count: {
      fontSize: type.micro,
      fontFamily: font.extraBold,
      color: colors.textMuted,
      paddingHorizontal: spacing.xs,
    },
    countCaps: { letterSpacing: 1.1, textTransform: "uppercase" },
    error: { fontSize: type.caption, color: colors.danger, textAlign: "center" },
    row: {
      flexDirection: "row",
      alignItems: "center",
      gap: spacing.sm,
      paddingHorizontal: layout.gutter,
      paddingVertical: layout.rowVertical,
    },
    name: { flex: 1, minWidth: 0, fontSize: type.body, color: colors.text },
    chip: {
      paddingHorizontal: spacing.md,
      paddingVertical: spacing.xs + 2,
      borderRadius: radius.pill,
      backgroundColor: colors.accentSoft,
    },
    action: { fontSize: type.caption, fontFamily: font.extraBold, color: colors.text },
  });
