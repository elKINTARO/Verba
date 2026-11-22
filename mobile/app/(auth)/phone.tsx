import { useRouter } from "expo-router";
import { useState } from "react";
import { Keyboard, StyleSheet, Text } from "react-native";

import { PhoneField } from "@/components/PhoneField";
import { OnboardingScreen } from "@/components/OnboardingScreen";
import { PrimaryButton } from "@/components/PrimaryButton";
import { DEFAULT_COUNTRY, toE164, type Country } from "@/constants/countries";
import { font, spacing, type, type ThemeColors } from "@/constants/theme";
import { useGoBack } from "@/hooks/useGoBack";
import { useThemedStyles } from "@/hooks/useTheme";
import { useRequestPhoneCode } from "@/hooks/useAuth";
import { useT } from "@/i18n/useT";
import { apiErrorText } from "@/services/api";

export default function PhoneScreen() {
  const [country, setCountry] = useState<Country>(DEFAULT_COUNTRY);
  const [digits, setDigits] = useState("");
  const request = useRequestPhoneCode();
  const router = useRouter();
  const goBack = useGoBack("/(auth)/welcome");
  const t = useT();
  const styles = useThemedStyles(makeStyles);

  const onChange = (nextCountry: Country, entered: string) => {
    const entry = { country: nextCountry, digits: entered };
    if (entry.country !== country) setCountry(entry.country);
    const next = entry.digits.slice(0, 15);
    setDigits(next);
    if (next.length >= entry.country.digits && digits.length < entry.country.digits) {
      Keyboard.dismiss();
    }
  };

  const complete = digits.length >= country.digits;

  const onSubmit = () => {
    const phone = toE164(digits, country);
    request.mutate(phone, {
      onSuccess: () => router.push({ pathname: "/(auth)/verify", params: { phone } }),
    });
  };

  const errorText = apiErrorText(request.error, t, "error_invalid_phone");

  return (
    <OnboardingScreen
      step="phone"
      onBack={goBack}
      title={t("phone_title")}
      subtitle={t("phone_subtitle")}
      footer={
        <>
          <PrimaryButton
            title={t("action_get_code")}
            onPress={onSubmit}
            loading={request.isPending}
            disabled={!complete}
          />
          <Text style={styles.terms}>{t("terms_notice")}</Text>
        </>
      }
    >
      <Text style={styles.label}>{t("field_phone")}</Text>
      <PhoneField
        country={country}
        digits={digits}
        onChange={onChange}
        errored={!!errorText}
        autoFocus
      />
      {errorText ? <Text style={styles.error}>{errorText}</Text> : null}
    </OnboardingScreen>
  );
}

const makeStyles = (colors: ThemeColors) => StyleSheet.create({
  label: {
    fontSize: type.caption,
    fontFamily: font.bold,
    color: colors.textSecondary,
    marginBottom: spacing.sm,
  },
  error: { fontSize: type.caption, color: colors.danger, marginTop: spacing.sm },
  terms: { fontSize: type.caption, color: colors.textMuted, textAlign: "center" },
});
