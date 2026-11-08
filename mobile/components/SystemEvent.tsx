import Ionicons from "@expo/vector-icons/Ionicons";
import { StyleSheet, Text, View } from "react-native";

import { radius, spacing, type, type ThemeColors } from "@/constants/theme";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";
import { useT } from "@/i18n/useT";
import type { ChatEvent } from "@/types/chat";

const ICON = {
  member_added: "person-add-outline",
  member_removed: "person-remove-outline",
  member_left: "exit-outline",
  group_renamed: "pencil-outline",
} as const;

const SENTENCE = {
  member_added: "event_member_added",
  member_removed: "event_member_removed",
  member_left: "event_member_left",
  group_renamed: "event_group_renamed",
} as const;

export function SystemEvent({ event }: { event: ChatEvent }) {
  const t = useT();
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);

  const actor = event.actor_name;
  const target = event.target_name ?? t("deleted_user");

  return (
    <View style={styles.wrap}>
      <View testID={`system-event-${event.kind}`} style={styles.pill}>
        <Ionicons name={ICON[event.kind]} size={13} color={colors.textSecondary} />
        <Text style={styles.text}>
          {t(SENTENCE[event.kind])
            .replace("{actor}", actor)
            .replace("{name}", target)
            .replace("{title}", event.title ?? "")}
        </Text>
      </View>
    </View>
  );
}

const makeStyles = (colors: ThemeColors) => StyleSheet.create({
  wrap: { alignItems: "center", marginVertical: spacing.sm, paddingHorizontal: spacing.md },
  pill: {
    flexDirection: "row",
    alignItems: "center",
    flexWrap: "wrap",
    justifyContent: "center",
    gap: 6,
    maxWidth: "88%",
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: radius.field,
    backgroundColor: colors.field,
  },
  text: { fontSize: type.caption, color: colors.textSecondary, textAlign: "center" },
});
