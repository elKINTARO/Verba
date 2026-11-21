import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useState } from "react";
import {
  KeyboardAvoidingView,
  Platform,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { CodeInput } from "@/components/CodeInput";
import { Icon } from "@/components/Icon";
import { IconHero } from "@/components/IconHero";
import { StepHeader } from "@/components/StepHeader";
import { PrimaryButton } from "@/components/PrimaryButton";
import { formatE164 } from "@/constants/countries";
import { control, font, layout, radius, spacing, type, type ThemeColors } from "@/constants/theme";
import { useGoBack } from "@/hooks/useGoBack";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";
import { useRequestPhoneCode, useVerifyPhoneCode } from "@/hooks/useAuth";
import { useT } from "@/i18n/useT";
import { apiErrorText } from "@/services/api";

const CODE_LENGTH = 6;
const RESEND_COOLDOWN_SECONDS = 60;
const ACCEPTED_PAUSE_MS = 500;

function mmss(total: number): string {
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
}

export default function VerifyScreen() {
  const { phone } = useLocalSearchParams<{ phone: string }>();
  const [code, setCode] = useState("");
  const [resendAt, setResendAt] = useState(() => Date.now() + RESEND_COOLDOWN_SECONDS * 1000);
  const [now, setNow] = useState(() => Date.now());
  const cooldown = Math.max(0, Math.ceil((resendAt - now) / 1000));
  const verify = useVerifyPhoneCode();
  const resend = useRequestPhoneCode();
  const router = useRouter();
  const goBack = useGoBack("/(auth)/phone");
  const insets = useSafeAreaInsets();
  const t = useT();
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);

  useEffect(() => {
    if (cooldown <= 0) return;
    const id = setTimeout(() => setNow(Date.now()), 1000);
    return () => clearTimeout(id);
  }, [cooldown, now]);

  const [acceptedRoute, setAcceptedRoute] = useState<string | null>(null);

  useEffect(() => {
    if (!acceptedRoute) return;
    const id = setTimeout(() => {
      if (router.canDismiss()) router.dismissAll();
      router.replace(acceptedRoute as never);
    }, ACCEPTED_PAUSE_MS);
    return () => clearTimeout(id);
  }, [acceptedRoute, router]);

  const verifyCode = (value: string) => {
    if (verify.isPending || acceptedRoute) return;
    verify.mutate(
      { phone, code: value },
      { onSuccess: (data) => setAcceptedRoute(data.is_new_user ? "/(auth)/about" : "/") },
    );
  };

  const onVerify = () => verifyCode(code);

  const onResend = () => {
    resend.mutate(phone, {
      onSuccess: () => {
        setResendAt(Date.now() + RESEND_COOLDOWN_SECONDS * 1000);
        setNow(Date.now());
        setCode("");
      },
    });
  };

  const errorText =
    apiErrorText(verify.error, t, "error_invalid_code") ??
    apiErrorText(resend.error, t, "error_save_failed");

  return (
    <KeyboardAvoidingView
      style={styles.flex}
      behavior={Platform.OS === "ios" ? "padding" : "height"}
    >
      <ScrollView
        contentContainerStyle={[styles.container, { paddingTop: insets.top + spacing.md }]}
        keyboardShouldPersistTaps="handled"
      >
        <StepHeader step="verify" onBack={acceptedRoute ? undefined : goBack} />

        <IconHero
          align="start"
          icon="lock"
          title={t("verify_title")}
          subtitle={`${t("code_sent_to")} ${formatE164(phone ?? "")}`}
        />

        <Text style={styles.label}>{t("field_code")}</Text>
        <CodeInput
          value={code}
          onChange={(next) => {
            if (verify.error) verify.reset();
            setCode(next);
          }}
          onComplete={verifyCode}
          length={CODE_LENGTH}
          placeholder={t("code_hint").replace("{n}", String(CODE_LENGTH))}
          invalid={!!verify.error}
          accepted={!!acceptedRoute}
          autoFocus
        />

        {errorText ? <Text style={styles.error}>{errorText}</Text> : null}

        <View style={styles.actions}>
          <PrimaryButton
            title={t("action_verify")}
            onPress={onVerify}
            loading={verify.isPending}
            disabled={code.length < CODE_LENGTH}
          />
          {cooldown > 0 ? (
            <View style={styles.wait}>
              <Icon name="clock" size={16} color={colors.accent} />
              <Text style={styles.waitLabel}>{t("resend_in")}</Text>
              <Text style={styles.countdown}>{mmss(cooldown)}</Text>
            </View>
          ) : (
            <PrimaryButton
              variant="secondary"
              title={t("action_resend")}
              onPress={onResend}
              disabled={resend.isPending}
            />
          )}
        </View>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const makeStyles = (colors: ThemeColors) => StyleSheet.create({
  flex: { flex: 1, backgroundColor: colors.screen },
  container: { paddingHorizontal: layout.gutter, paddingBottom: spacing.lg, flexGrow: 1 },
  label: {
    fontSize: type.caption,
    fontFamily: font.bold,
    letterSpacing: 0.6,
    color: colors.textSecondary,
    textTransform: "uppercase",
    marginTop: spacing.xs,
    marginStart: spacing.xs,
    marginBottom: spacing.sm,
  },
  error: { fontSize: type.caption, color: colors.danger, marginTop: spacing.sm },
  actions: { gap: spacing.sm, marginTop: layout.cardRow },
  wait: {
    minHeight: control.button,
    borderRadius: radius.button,
    backgroundColor: colors.field,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 6,
  },
  waitLabel: { fontSize: type.caption, color: colors.textSecondary },
  countdown: { fontSize: type.caption, fontFamily: font.extraBold, color: colors.text },
});
