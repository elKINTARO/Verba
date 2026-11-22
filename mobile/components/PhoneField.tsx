import { useId, useState } from "react";
import {
  InputAccessoryView,
  Keyboard,
  Platform,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";

import { LinearGradient } from "expo-linear-gradient";

import { ActionSheet } from "@/components/ActionSheet";
import { Icon } from "@/components/Icon";
import {
  COUNTRIES,
  formatNational,
  OTHER_COUNTRY,
  parseEntry,
  type Country,
} from "@/constants/countries";
import { control, font, radius, spacing, type, type ThemeColors } from "@/constants/theme";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";
import { useT } from "@/i18n/useT";

export function PhoneField({
  country,
  digits,
  onChange,
  errored = false,
  autoFocus = false,
  testID = "phone-input",
}: {
  country: Country;
  digits: string;
  onChange: (country: Country, digits: string) => void;
  errored?: boolean;
  autoFocus?: boolean;
  testID?: string;
}) {
  const [focused, setFocused] = useState(false);
  const [pickerOpen, setPickerOpen] = useState(false);
  const doneBarId = useId();
  const t = useT();
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);

  return (
    <>
      <View style={styles.row}>
        <Pressable style={styles.countryPill} onPress={() => setPickerOpen(true)}>
          {country === OTHER_COUNTRY ? (
            <Text style={styles.flag}>{country.flag}</Text>
          ) : (
            <View style={styles.codeTag}>
              <LinearGradient
                colors={[colors.lensSky, colors.lensSand]}
                start={{ x: 0, y: 0 }}
                end={{ x: 1, y: 1 }}
                style={styles.codeTagFill}
              />
              <Text style={styles.code}>{country.code}</Text>
            </View>
          )}
          <Text style={styles.dial}>{country.dial}</Text>
          <Icon name="chevron-down" size={16} color={colors.textSecondary} />
        </Pressable>

        <TextInput
          style={[styles.input, focused && styles.inputFocused, errored && styles.inputError]}
          value={formatNational(digits, country)}
          testID={testID}
          onChangeText={(text) => {
            const entry = parseEntry(text, country);
            onChange(entry.country, entry.digits);
          }}
          onFocus={() => setFocused(true)}
          onBlur={() => setFocused(false)}
          keyboardType="phone-pad"
          inputAccessoryViewID={Platform.OS === "ios" ? doneBarId : undefined}
          autoComplete="tel"
          autoFocus={autoFocus}
          placeholder={formatNational("0".repeat(country.digits), country)}
          placeholderTextColor={colors.textMuted}
        />
      </View>

      {Platform.OS === "ios" ? (
        <InputAccessoryView nativeID={doneBarId}>
          <View style={styles.doneBar}>
            <Pressable
              testID={`${testID}-done`}
              onPress={() => Keyboard.dismiss()}
              hitSlop={8}
              accessibilityRole="button"
            >
              <Text style={styles.doneText}>{t("action_done")}</Text>
            </Pressable>
          </View>
        </InputAccessoryView>
      ) : null}

      <ActionSheet
        visible={pickerOpen}
        title={t("select_country")}
        onClose={() => setPickerOpen(false)}
        actions={[...COUNTRIES, OTHER_COUNTRY].map((c) => ({
          key: c.code,
          label:
            c === OTHER_COUNTRY
              ? `${c.flag}  ${t("country_other")}  ${c.dial}`
              : `${c.flag}  ${c.name}  ${c.dial}`,
          onPress: () => {
            onChange(c, "");
            setPickerOpen(false);
          },
        }))}
      />
    </>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    row: { flexDirection: "row", direction: "ltr", gap: spacing.sm },
    countryPill: {
      flexDirection: "row",
      alignItems: "center",
      gap: spacing.sm,
      height: control.entry,
      paddingHorizontal: spacing.sm + spacing.xs,
      borderWidth: 2,
      borderColor: "transparent",
      borderRadius: radius.entry,
      backgroundColor: colors.field,
    },
    flag: { fontSize: type.entry },
    codeTag: {
      borderRadius: radius.check,
      overflow: "hidden",
      paddingHorizontal: spacing.xs + 2,
      zIndex: 0,
    },
    codeTagFill: { ...StyleSheet.absoluteFill, zIndex: -1 },
    code: { fontSize: type.micro, fontFamily: font.extraBold, color: colors.onLens, letterSpacing: 0.4 },
    dial: { fontSize: type.body, fontFamily: font.bold, color: colors.text },
    input: {
      flex: 1,
      minWidth: 0,
      minHeight: control.entry,
      paddingHorizontal: spacing.md,
      borderWidth: 2,
      borderColor: "transparent",
      borderRadius: radius.entry,
      backgroundColor: colors.field,
      fontSize: type.entry,
      fontFamily: font.bold,
      letterSpacing: 0.4,
      color: colors.text,
      outlineWidth: 0,
    },
    inputFocused: { borderColor: colors.lensSky, backgroundColor: colors.surface },
    inputError: { borderColor: colors.danger },
    doneBar: {
      alignItems: "flex-end",
      paddingHorizontal: spacing.md,
      paddingVertical: spacing.sm,
      backgroundColor: colors.surface,
      borderTopWidth: StyleSheet.hairlineWidth,
      borderTopColor: colors.border,
    },
    doneText: { fontSize: type.body, fontFamily: font.bold, color: colors.accent },
  });
