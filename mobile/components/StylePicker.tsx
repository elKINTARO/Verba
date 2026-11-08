import Ionicons from "@expo/vector-icons/Ionicons";
import { Pressable, StyleSheet, Text, View } from "react-native";

import { Sheet } from "@/components/Sheet";
import { font, layout, spacing, type, type ThemeColors } from "@/constants/theme";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";
import { useT } from "@/i18n/useT";
import type { StylePreference } from "@/types/chat";

type Option = {
  value: StylePreference;
  label: "style_casual" | "style_auto" | "style_business" | "style_gentle" | "style_blunt";
  hint: "style_casual_hint" | "style_auto_hint" | "style_business_hint" | "style_gentle_hint" | "style_blunt_hint";
};

export const STYLE_ICON: Record<StylePreference, keyof typeof Ionicons.glyphMap> = {
  casual: "happy-outline",
  auto: "chatbox-outline",
  business: "briefcase-outline",
  gentle: "heart-outline",
  blunt: "sad-outline",
};

const OPTIONS: Option[] = [
  { value: "casual", label: "style_casual", hint: "style_casual_hint" },
  { value: "auto", label: "style_auto", hint: "style_auto_hint" },
  { value: "business", label: "style_business", hint: "style_business_hint" },
  { value: "gentle", label: "style_gentle", hint: "style_gentle_hint" },
  { value: "blunt", label: "style_blunt", hint: "style_blunt_hint" },
];

export function StylePicker({
  visible,
  value,
  onSelect,
  onClose,
}: {
  visible: boolean;
  value: StylePreference;
  onSelect: (style: StylePreference) => void;
  onClose: () => void;
}) {
  const t = useT();
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);
  return (
    <Sheet visible={visible} title={t("style_title")} onClose={onClose}>
      {OPTIONS.map((option) => (
        <Pressable
          key={option.value}
          testID={`style-option-${option.value}`}
          accessibilityRole="radio"
          accessibilityState={{ selected: value === option.value }}
          style={styles.row}
          onPress={() => onSelect(option.value)}
        >
          <Ionicons
            testID={`style-icon-${option.value}`}
            name={STYLE_ICON[option.value]}
            size={22}
            color={colors.text}
          />
          <Text style={styles.label}>
            {t(option.label)} · {t(option.hint)}
          </Text>
          {value === option.value ? (
            <Ionicons testID={`style-check-${option.value}`} name="checkmark" size={20} color={colors.text} />
          ) : null}
        </Pressable>
      ))}
    </Sheet>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    row: {
      flexDirection: "row",
      alignItems: "center",
      gap: spacing.md,
      paddingVertical: layout.cardRow,
    },
    label: { flexShrink: 1, fontSize: type.body, fontFamily: font.bold, color: colors.text },
  });
