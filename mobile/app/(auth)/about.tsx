import { LinearGradient } from "expo-linear-gradient";
import { useRouter } from "expo-router";
import { useState } from "react";
import { StyleSheet, Text, View } from "react-native";

import { Avatar } from "@/components/Avatar";
import { AvatarPicker } from "@/components/AvatarPicker";
import { OnboardingScreen } from "@/components/OnboardingScreen";
import { PrimaryButton } from "@/components/PrimaryButton";
import { TextField } from "@/components/TextField";
import { avatar, spacing, type, type ThemeColors } from "@/constants/theme";
import { useSession, useUpdateProfile } from "@/hooks/useAuth";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";
import { useT } from "@/i18n/useT";
import { apiErrorText } from "@/services/api";

const RING = 3;

// The last sign-up step: how others will see you. The picture saves at the tap;
// the name goes with the button that opens the app.
export default function AboutScreen() {
  const { data: user } = useSession();
  const [name, setName] = useState(user?.display_name ?? "");
  const update = useUpdateProfile();
  const router = useRouter();
  const t = useT();
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);

  const canContinue = name.trim().length > 0;

  const onContinue = () => {
    if (!canContinue) return;
    update.mutate(
      { display_name: name.trim() },
      // An account sent here from the app may still owe the gender question.
      { onSuccess: () => router.replace(user?.gender === null ? "/(auth)/gender" : "/") },
    );
  };

  const errorText = apiErrorText(update.error, t, "error_save_failed");

  return (
    <OnboardingScreen
      onBack={router.canGoBack() ? () => router.back() : undefined}
      title={t("about_title")}
      subtitle={t("about_subtitle")}
      footer={
        <>
          {errorText ? <Text style={styles.error}>{errorText}</Text> : null}
          <PrimaryButton
            variant="lens"
            title={t("action_start_chatting")}
            onPress={onContinue}
            loading={update.isPending}
            disabled={!canContinue}
          />
        </>
      }
    >
      <View style={styles.portrait}>
        <LinearGradient
          colors={[colors.lensSky, colors.lensSand, colors.surface, colors.lensSky]}
          start={{ x: 0, y: 0 }}
          end={{ x: 1, y: 1 }}
          style={styles.ring}
        >
          <Avatar name={name} size={avatar.hero - RING * 2} preset={user?.avatar_preset ?? undefined} />
        </LinearGradient>
      </View>
      <View style={styles.choices}>
        <AvatarPicker name={name} />
      </View>

      <TextField
        label={t("field_name")}
        value={name}
        onChangeText={setName}
        placeholder={t("placeholder_name")}
        autoFocus
        autoCapitalize="words"
        maxLength={120}
        returnKeyType="done"
        onSubmitEditing={onContinue}
        error={!!errorText}
        testID="about-name"
      />
    </OnboardingScreen>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    portrait: { alignItems: "center", marginBottom: spacing.md },
    ring: {
      width: avatar.hero,
      height: avatar.hero,
      borderRadius: avatar.hero / 2,
      padding: RING,
      alignItems: "center",
      justifyContent: "center",
    },
    // The row scrolls edge to edge, past the column's side padding.
    choices: { marginHorizontal: -spacing.lg, paddingHorizontal: spacing.md, marginBottom: spacing.lg },
    error: { fontSize: type.caption, color: colors.danger },
  });
