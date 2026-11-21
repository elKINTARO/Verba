import { useRouter } from "expo-router";
import { useState } from "react";
import {
  Keyboard,
  KeyboardAvoidingView,
  Platform,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { PhoneField } from "@/components/PhoneField";
import { IconHero } from "@/components/IconHero";
import { StepHeader } from "@/components/StepHeader";
import { PrimaryButton } from "@/components/PrimaryButton";
import { DEFAULT_COUNTRY, toE164, type Country } from "@/constants/countries";
import { font, layout, spacing, type, type ThemeColors } from "@/constants/theme";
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
  const insets = useSafeAreaInsets();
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
    <KeyboardAvoidingView
      style={styles.flex}
      behavior={Platform.OS === "ios" ? "padding" : "height"}
    >
      <ScrollView
        contentContainerStyle={[styles.container, { paddingTop: insets.top + spacing.md }]}
        keyboardShouldPersistTaps="handled"
      >
        <StepHeader step="phone" onBack={goBack} />
        <IconHero
          align="start"
          icon="phone"
          title={t("phone_title")}
          subtitle={t("phone_subtitle")}
        />

        <Text style={styles.label}>{t("field_phone")}</Text>
        <PhoneField
          country={country}
          digits={digits}
          onChange={onChange}
          errored={!!errorText}
          autoFocus
        />

        {errorText ? <Text style={styles.error}>{errorText}</Text> : null}

        <View style={styles.spacer} />
        <View style={styles.submit}>
          <PrimaryButton
            title={t("action_get_code")}
            onPress={onSubmit}
            loading={request.isPending}
            disabled={!complete}
          />
        </View>
        <Text style={styles.terms}>{t("terms_notice")}</Text>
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
    color: colors.textSecondary,
    marginTop: spacing.xs,
    marginStart: spacing.xs,
    marginBottom: spacing.sm,
  },
  error: { fontSize: type.caption, color: colors.danger, marginTop: spacing.sm },

  spacer: { flexGrow: 1 },
  submit: { marginTop: layout.cardRow },
  terms: {
    fontSize: type.caption,
    color: colors.textMuted,
    textAlign: "center",
    marginTop: spacing.md,
  },
});
