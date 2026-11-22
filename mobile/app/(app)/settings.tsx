import { useRouter } from "expo-router";
import { Platform, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";

import { Avatar } from "@/components/Avatar";
import { Icon } from "@/components/Icon";
import { SettingsGroup } from "@/components/SettingsGroup";
import { SettingsRow } from "@/components/SettingsRow";
import { ToggleRow } from "@/components/ToggleRow";
import { ScreenTitle } from "@/components/ScreenTitle";
import { formatE164 } from "@/constants/countries";
import { avatar, layout, radius, spacing, type, type ThemeColors, font } from "@/constants/theme";
import { useSession, useUpdateProfile } from "@/hooks/useAuth";
import { useNotificationPermission } from "@/hooks/useNotificationPermission";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";
import { LANGUAGES } from "@/constants/languages";
import type { TKey } from "@/i18n/strings";
import { useT } from "@/i18n/useT";
import { apiErrorText } from "@/services/api";
import { appVersion } from "@/services/appVersion";
import type { ThemePreference } from "@/services/themePref";
import { MIRROR_ICONS, RTL_LAYOUT } from "@/services/layoutDirection";

const SUMMARY_CODES = 3;

function languagesSummary(reading: string | undefined, codes: string[]): string {
  const flag = LANGUAGES.find((lang) => lang.code === reading)?.flag ?? reading?.toUpperCase() ?? "";
  if (!codes.length) return flag;
  const shown = codes.slice(0, SUMMARY_CODES).map((code) => code.toUpperCase()).join(", ");
  const rest = codes.length > SUMMARY_CODES ? ` +${codes.length - SUMMARY_CODES}` : "";
  return `${flag} + ${shown}${rest}`;
}

const THEME_OPTIONS: { key: ThemePreference; label: TKey }[] = [
  { key: "light", label: "theme_light" },
  { key: "dark", label: "theme_dark" },
  { key: "system", label: "theme_system" },
];

export default function SettingsScreen() {
  const { data: user } = useSession();
  const update = useUpdateProfile();
  const router = useRouter();
  const t = useT();
  const { colors, preference, setPreference } = useTheme();
  const styles = useThemedStyles(makeStyles);
  const notifications = useNotificationPermission();

  const realtimeOn = user?.realtime_translation_enabled ?? true;


  const sectionLabel = (key: TKey) => (
    <Text style={[styles.section, !RTL_LAYOUT && styles.sectionCaps]}>{t(key)}</Text>
  );

  return (
    <View style={styles.screen}>
      <ScreenTitle title={t("settings_title")} />
      <ScrollView contentContainerStyle={styles.container}>
        <Pressable
          onPress={() => router.push("/(auth)/profile")}
          accessibilityRole="button"
          style={styles.profileCard}
        >
          <Avatar name={user?.display_name ?? ""} size={avatar.chat} preset={user?.avatar_preset ?? undefined} />
          <View style={styles.profileMiddle}>
            <Text style={styles.profileName} numberOfLines={1}>
              {user?.display_name}
            </Text>
            <Text style={styles.profileId}>{formatE164(user?.phone ?? "")}</Text>
          </View>
          <Icon name="chevron-right" size={18} color={colors.textMuted} mirror={MIRROR_ICONS} />
        </Pressable>

        {sectionLabel("settings_section_translation")}
        <SettingsGroup flat>
          <ToggleRow
            flat
            icon="captions"
            label={t("realtime_translation")}
            value={realtimeOn}
            onValueChange={(value) => update.mutate({ realtime_translation_enabled: value })}
          />
          <SettingsRow flat
            icon="globe"
            label={t("understood_languages_label")}
            value={languagesSummary(user?.reading_language, user?.understood_languages ?? [])}
            onPress={() => router.push("/understood-languages")}
          />
        </SettingsGroup>
        {update.error ? (
          <Text style={styles.error}>{apiErrorText(update.error, t, "error_save_failed")}</Text>
        ) : null}

        {sectionLabel("settings_section_general")}
        <View testID="settings-general">
          <SettingsGroup flat>
            <View>
              <SettingsRow flat icon="contrast" label={t("appearance")} />
              <View style={styles.segment}>
                {THEME_OPTIONS.map((option) => {
                  const active = preference === option.key;
                  return (
                    <Pressable
                      key={option.key}
                      onPress={() => setPreference(option.key)}
                      accessibilityRole="button"
                      accessibilityState={{ selected: active }}
                      style={[styles.segmentItem, active && styles.segmentItemActive]}
                    >
                      <Text style={active ? styles.segmentTextActive : styles.segmentText}>
                        {t(option.label)}
                      </Text>
                    </Pressable>
                  );
                })}
              </View>
            </View>
            {notifications.permission ? (
              <SettingsRow flat
                icon="bell"
                label={t("notifications_label")}
                hint={notifications.permission.granted ? undefined : t("notifications_off_hint")}
                value={notifications.permission.granted ? t("notifications_on") : undefined}
                onPress={() => void notifications.turnOn()}
              />
            ) : null}
          </SettingsGroup>
        </View>

        {sectionLabel("settings_section_account")}
        <View testID="settings-account">
          <SettingsGroup flat>
            <SettingsRow flat icon="ban" label={t("blocked_title")} onPress={() => router.push("/blocked")} />
            <SettingsRow flat
              icon="logout"
              tone="danger"
              label={t("action_logout")}
              chevron={false}
              onPress={() => router.push("/account/logout")}
            />
            <SettingsRow flat
              icon="logout"
              tone="danger"
              label={t("action_logout_all")}
              chevron={false}
              onPress={() => router.push("/account/logout-all")}
            />
            <SettingsRow flat
              icon="trash"
              tone="danger"
              label={t("action_delete_account")}
              onPress={() => router.push("/account/delete")}
            />
          </SettingsGroup>
        </View>
        {user?.is_admin && Platform.OS === "web" ? (
          <>
            {sectionLabel("settings_section_admin")}
            <SettingsGroup flat>
              {user.manages_people ? (
                <SettingsRow flat
                  icon="users"
                  label={t("admin_people")}
                  onPress={() => router.push("/admin/people")}
                />
              ) : null}
              <SettingsRow flat
                icon="plus"
                label={t("admin_appoint")}
                onPress={() => router.push("/admin/appoint")}
              />
              <SettingsRow flat
                icon="storage"
                label={t("admin_usage")}
                onPress={() => router.push("/admin/usage")}
              />
              <SettingsRow flat
                icon="message-text"
                label={t("admin_reports")}
                onPress={() => router.push("/admin/translation-reports")}
              />
              <SettingsRow flat
                icon="info"
                label={t("admin_content_reports")}
                onPress={() => router.push("/admin/content-reports")}
              />
            </SettingsGroup>
          </>
        ) : null}

        <Text testID="app-version" selectable style={styles.version}>
          {appVersion()}
        </Text>
      </ScrollView>
    </View>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    screen: { flex: 1, backgroundColor: colors.screen },
    container: { paddingBottom: layout.gutter },
    profileCard: {
      flexDirection: "row",
      alignItems: "center",
      gap: spacing.sm,
      paddingHorizontal: layout.gutter,
      paddingVertical: spacing.md,
    },
    profileMiddle: { flex: 1, minWidth: 0 },
    profileName: { fontSize: type.entry - 3, fontFamily: font.extraBold, color: colors.text },
    profileId: { fontSize: type.body - 2, color: colors.textSecondary, marginTop: 2, direction: "ltr" },
    section: {
      fontSize: type.micro,
      fontFamily: font.extraBold,
      color: colors.textMuted,
      paddingHorizontal: layout.gutter,
      paddingTop: spacing.lg - 2,
      paddingBottom: spacing.sm - 2,
    },
    sectionCaps: { letterSpacing: 1.1, textTransform: "uppercase" },
    error: { color: colors.danger, fontSize: type.caption, paddingHorizontal: layout.gutter },
    version: {
      textAlign: "center",
      fontSize: type.caption,
      color: colors.textMuted,
      marginTop: spacing.lg,
    },
    segment: {
      flexDirection: "row",
      gap: spacing.xs,
      backgroundColor: colors.field,
      borderRadius: radius.field,
      padding: spacing.xs,
      marginHorizontal: layout.gutter,
      marginBottom: spacing.sm + 4,
    },
    segmentItem: {
      flex: 1,
      paddingVertical: spacing.sm,
      borderRadius: radius.field - 4,
      alignItems: "center",
    },
    segmentItemActive: { backgroundColor: colors.accent },
    segmentText: { fontSize: type.caption, color: colors.textSecondary, fontFamily: font.bold },
    segmentTextActive: { fontSize: type.caption, color: colors.onAccent, fontFamily: font.bold },
  });
