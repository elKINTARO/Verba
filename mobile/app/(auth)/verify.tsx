import { useLocalSearchParams, useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import Svg, { Circle } from "react-native-svg";

import { CodeInput } from "@/components/CodeInput";
import { Icon } from "@/components/Icon";
import { OnboardingScreen } from "@/components/OnboardingScreen";
import { PrimaryButton } from "@/components/PrimaryButton";
import { formatE164 } from "@/constants/countries";
import { font, spacing, type, type ThemeColors } from "@/constants/theme";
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
  const [resendAt, setResendAt] = useState(
    () => Date.now() + RESEND_COOLDOWN_SECONDS * 1000,
  );
  const [now, setNow] = useState(() => Date.now());
  const cooldown = Math.max(0, Math.ceil((resendAt - now) / 1000));
  const verify = useVerifyPhoneCode();
  const resend = useRequestPhoneCode();
  const router = useRouter();
  const goBack = useGoBack("/(auth)/phone");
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
      {
        onSuccess: (data) =>
          setAcceptedRoute(data.is_new_user ? "/(auth)/reading" : "/"),
      },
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
    <OnboardingScreen
      step="verify"
      onBack={acceptedRoute ? undefined : goBack}
      title={t("verify_title")}
      subtitle={
        <>
          {`${t("code_sent_to")} `}
          <Text style={styles.phone}>{formatE164(phone ?? "")}</Text>
        </>
      }
      footer={
        <PrimaryButton
          title={t("action_verify")}
          onPress={onVerify}
          loading={verify.isPending}
          disabled={code.length < CODE_LENGTH}
        />
      }
    >
      <CodeInput
        value={code}
        onChange={(next) => {
          if (verify.error) verify.reset();
          setCode(next);
        }}
        onComplete={verifyCode}
        length={CODE_LENGTH}
        accessibilityLabel={t("field_code")}
        invalid={!!verify.error}
        accepted={!!acceptedRoute}
        autoFocus
      />

      {errorText ? <Text style={styles.error}>{errorText}</Text> : null}

      {cooldown > 0 ? (
        <View style={styles.wait}>
          <ResendRing left={cooldown / RESEND_COOLDOWN_SECONDS} />
          <Text style={styles.waitLabel}>{t("resend_in")}</Text>
          <Text style={styles.countdown}>{mmss(cooldown)}</Text>
        </View>
      ) : (
        <Pressable
          style={styles.wait}
          onPress={onResend}
          disabled={resend.isPending}
          accessibilityRole="button"
          hitSlop={8}
        >
          <Icon name="refresh" size={20} color={colors.link} />
          <Text style={styles.link}>{t("action_resend")}</Text>
        </Pressable>
      )}
      {acceptedRoute ? null : (
        <Pressable
          onPress={goBack}
          accessibilityRole="button"
          hitSlop={8}
          style={styles.change}
        >
          <Text style={styles.link}>{t("change_number")}</Text>
        </Pressable>
      )}
    </OnboardingScreen>
  );
}

const RING = 36;
const RING_STROKE = 4;
const RING_R = (RING - RING_STROKE) / 2;
const RING_LENGTH = 2 * Math.PI * RING_R;

// How much of the wait is left, as a ring that empties towards the resend.
function ResendRing({ left }: { left: number }) {
  const { colors } = useTheme();
  return (
    <View
      testID="resend-ring"
      accessibilityElementsHidden
      importantForAccessibility="no-hide-descendants"
    >
      <Svg width={RING} height={RING}>
        <Circle
          cx={RING / 2}
          cy={RING / 2}
          r={RING_R}
          stroke={colors.border}
          strokeWidth={RING_STROKE}
          fill="none"
        />
        <Circle
          cx={RING / 2}
          cy={RING / 2}
          r={RING_R}
          stroke={colors.lensSky}
          strokeWidth={RING_STROKE}
          strokeLinecap="round"
          fill="none"
          strokeDasharray={RING_LENGTH}
          strokeDashoffset={RING_LENGTH * (1 - left)}
          transform={`rotate(-90 ${RING / 2} ${RING / 2})`}
        />
      </Svg>
    </View>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    phone: { fontFamily: font.bold, color: colors.text },
    error: {
      fontSize: type.caption,
      color: colors.danger,
      marginTop: spacing.sm,
    },
    wait: {
      flexDirection: "row",
      alignItems: "center",
      gap: spacing.sm,
      marginTop: spacing.lg,
      alignSelf: "flex-start",
    },
    waitLabel: { fontSize: type.small, color: colors.textSecondary },
    countdown: {
      fontSize: type.small,
      fontFamily: font.extraBold,
      color: colors.text,
    },
    change: { marginTop: spacing.md, alignSelf: "flex-start" },
    link: { fontSize: type.small, fontFamily: font.bold, color: colors.link },
  });
