import { useState } from "react";
import { ScrollView, StyleSheet, Text, View } from "react-native";

import { Avatar } from "@/components/Avatar";
import { AvatarPicker } from "@/components/AvatarPicker";
import { GenderPicker } from "@/components/GenderPicker";
import { ScreenTitle } from "@/components/ScreenTitle";
import { PrimaryButton } from "@/components/PrimaryButton";
import { TextField } from "@/components/TextField";
import { formatE164 } from "@/constants/countries";
import { avatar, layout, spacing, type, type ThemeColors, font } from "@/constants/theme";
import { useThemedStyles } from "@/hooks/useTheme";
import { useSession, useUpdateProfile } from "@/hooks/useAuth";
import { useT } from "@/i18n/useT";
import { apiErrorText } from "@/services/api";

export default function ProfileScreen() {
  const { data: user } = useSession();
  const [displayName, setDisplayName] = useState(user?.display_name ?? "");
  const update = useUpdateProfile();
  const genderUpdate = useUpdateProfile();
  const t = useT();
  const styles = useThemedStyles(makeStyles);

  const onSave = () => update.mutate({ display_name: displayName.trim() });
  const errorText = apiErrorText(update.error, t, "error_save_failed");
  const saved = update.isSuccess && displayName.trim() === user?.display_name;
  const genderError = apiErrorText(genderUpdate.error, t, "error_save_failed");

  return (
    <View style={styles.screen}>
      <ScreenTitle back />
      <ScrollView contentContainerStyle={styles.container}>

      <View style={styles.avatarWrap}>
        <Avatar name={user?.display_name ?? ""} size={avatar.profile} preset={user?.avatar_preset ?? undefined} />
      </View>
      <AvatarPicker name={user?.display_name ?? ""} />

      <TextField
        label={t("field_name")}
        value={displayName}
        onChangeText={setDisplayName}
        returnKeyType="done"
        onSubmitEditing={() => {
          if (displayName.trim() && displayName.trim() !== user?.display_name) onSave();
        }}
      />
      <TextField
        label={t("field_phone")}
        value={formatE164(user?.phone ?? "")}
        editable={false}
        style={styles.readOnly}
      />
      {errorText ? <Text style={styles.error}>{errorText}</Text> : null}
      {saved ? (
        <Text testID="profile-saved" style={styles.saved}>
          {t("profile_saved")}
        </Text>
      ) : null}
      <PrimaryButton
        title={t("action_save")}
        onPress={onSave}
        loading={update.isPending}
        disabled={displayName.trim().length === 0 || displayName.trim() === user?.display_name}
        />

      <Text style={styles.section}>{t("gender_title")}</Text>
      <Text style={styles.hint}>{t("gender_hint")}</Text>
      <GenderPicker
        value={user?.gender}
        onChange={(gender) => genderUpdate.mutate({ gender })}
        disabled={genderUpdate.isPending}
      />
      {genderError ? (
        <Text testID="gender-error" style={styles.error}>
          {genderError}
        </Text>
      ) : null}
      </ScrollView>
    </View>
  );
}

const makeStyles = (colors: ThemeColors) => StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.screen },
  container: { paddingHorizontal: layout.gutter, paddingBottom: layout.gutter },
  avatarWrap: { alignItems: "center", marginBottom: spacing.lg },
  readOnly: { color: colors.text, direction: "ltr" },
  error: { color: colors.danger, marginBottom: spacing.sm },
  saved: { color: colors.accent, fontSize: type.caption, marginBottom: spacing.sm },
  section: {
    fontSize: type.caption,
    fontFamily: font.bold,
    letterSpacing: 0.6,
    color: colors.textSecondary,
    textTransform: "uppercase",
    marginTop: spacing.xl,
  },
  hint: {
    fontSize: type.caption,
    color: colors.textSecondary,
    marginTop: spacing.xs,
    marginBottom: spacing.md,
    lineHeight: 20,
  },
});
