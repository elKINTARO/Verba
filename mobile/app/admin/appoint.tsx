import { Redirect } from "expo-router";
import { useState } from "react";
import { ScrollView, StyleSheet, Text, View } from "react-native";

import { PhoneField } from "@/components/PhoneField";
import { PrimaryButton } from "@/components/PrimaryButton";
import { ScreenTitle } from "@/components/ScreenTitle";
import { DEFAULT_COUNTRY, toE164, type Country } from "@/constants/countries";
import { layout, spacing, type, type ThemeColors } from "@/constants/theme";
import { useAppointAdmin } from "@/hooks/useAdmin";
import { useSession } from "@/hooks/useAuth";
import { useThemedStyles } from "@/hooks/useTheme";
import { useT } from "@/i18n/useT";
import { ApiError, apiErrorText } from "@/services/api";

export default function AdminAppointScreen() {
  const t = useT();
  const styles = useThemedStyles(makeStyles);
  const { data: me } = useSession();
  const appoint = useAppointAdmin();
  const [country, setCountry] = useState<Country>(DEFAULT_COUNTRY);
  const [digits, setDigits] = useState("");

  if (me && !me.is_admin) return <Redirect href="/(app)/settings" />;

  const error =
    appoint.error instanceof ApiError && appoint.error.status === 404
      ? t("admin_appoint_no_account")
      : apiErrorText(appoint.error, t, "error_action_failed");

  return (
    <View style={styles.screen}>
      <ScreenTitle title={t("admin_appoint")} back />
      <ScrollView contentContainerStyle={styles.container} keyboardShouldPersistTaps="handled">
        <Text style={styles.hint}>{t("admin_appoint_hint")}</Text>
        <PhoneField
          testID="appoint-phone"
          country={country}
          digits={digits}
          errored={!!error}
          onChange={(nextCountry, entered) => {
            setCountry(nextCountry);
            setDigits(entered.slice(0, 15));
            appoint.reset();
          }}
        />
        {error ? (
          <Text testID="appoint-error" style={styles.error}>
            {error}
          </Text>
        ) : null}
        {appoint.isSuccess ? (
          <Text testID="appoint-done" style={styles.done}>
            {t("admin_appoint_done")}
          </Text>
        ) : null}
        <View style={styles.button}>
          <PrimaryButton
            title={t("action_appoint")}
            onPress={() => appoint.mutate(toE164(digits, country))}
            loading={appoint.isPending}
            disabled={digits.length < country.digits}
          />
        </View>
      </ScrollView>
    </View>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    screen: { flex: 1, backgroundColor: colors.screen },
    container: { paddingHorizontal: layout.gutter, paddingBottom: layout.gutter },
    hint: { fontSize: type.caption, color: colors.textSecondary, marginBottom: spacing.md },
    error: { fontSize: type.caption, color: colors.danger, marginTop: spacing.sm },
    done: { fontSize: type.caption, color: colors.accent, marginTop: spacing.sm },
    button: { marginTop: spacing.lg },
  });
