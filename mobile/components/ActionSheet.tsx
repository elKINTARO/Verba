import { Pressable, StyleSheet, Text } from "react-native";

import { Sheet } from "@/components/Sheet";
import { font, layout, spacing, type, type ThemeColors } from "@/constants/theme";
import { useThemedStyles } from "@/hooks/useTheme";
import { useT } from "@/i18n/useT";

export type SheetAction = {
  key: string;
  label: string;
  destructive?: boolean;
  onPress: () => void;
};

export function ActionSheet({
  visible,
  title,
  actions,
  onClose,
}: {
  visible: boolean;
  title?: string;
  actions: SheetAction[];
  onClose: () => void;
}) {
  const t = useT();
  const styles = useThemedStyles(makeStyles);
  return (
    <Sheet visible={visible} title={title} heading="plain" onClose={onClose}>
      {actions.map((action) => (
        <Pressable
          key={action.key}
          style={styles.row}
          onPress={action.onPress}
          accessibilityRole="button"
        >
          <Text style={action.destructive ? styles.destructive : styles.label}>{action.label}</Text>
        </Pressable>
      ))}
      <Pressable style={styles.cancel} onPress={onClose} accessibilityRole="button">
        <Text style={styles.cancelText}>{t("action_cancel")}</Text>
      </Pressable>
    </Sheet>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    row: {
      paddingVertical: layout.cardRow,
      borderTopWidth: StyleSheet.hairlineWidth,
      borderTopColor: colors.hairline,
    },
    label: { fontSize: type.body, fontFamily: font.bold, color: colors.text },
    destructive: { fontSize: type.body, fontFamily: font.bold, color: colors.danger },
    cancel: { paddingTop: spacing.md, alignItems: "center" },
    cancelText: { fontSize: type.body, fontFamily: font.bold, color: colors.accent },
  });
