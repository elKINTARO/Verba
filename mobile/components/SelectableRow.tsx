import { Pressable, StyleSheet, Text, View } from "react-native";

import { Icon } from "@/components/Icon";
import { Avatar } from "@/components/Avatar";
import { avatar, layout, spacing, type, type ThemeColors, font } from "@/constants/theme";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";

export function SelectableRow({
  name,
  subtitle,
  selected,
  onPress,
  preset,
}: {
  name: string;
  preset?: number;
  subtitle?: string;
  selected: boolean;
  onPress: () => void;
}) {
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);

  return (
    <Pressable
      testID="selectable-row"
      onPress={onPress}
      accessibilityRole="checkbox"
      accessibilityState={{ checked: selected }}
      accessibilityLabel={name}
      style={({ pressed }) => [styles.row, pressed && styles.pressed]}
    >
      <Avatar name={name} size={avatar.row} preset={preset} />
      <View style={styles.middle}>
        <Text style={styles.name} numberOfLines={1}>
          {name}
        </Text>
        {subtitle ? (
          <Text style={styles.subtitle} numberOfLines={1}>
            {subtitle}
          </Text>
        ) : null}
      </View>
      <View
        testID={selected ? "row-selected" : "row-unselected"}
        style={[styles.tick, selected && { backgroundColor: colors.accent, borderColor: colors.accent }]}
      >
        {selected ? <Icon name="check" size={15} color={colors.onAccent} /> : null}
      </View>
    </Pressable>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    row: {
      flexDirection: "row",
      alignItems: "center",
      gap: spacing.sm,
      paddingHorizontal: layout.gutter,
      paddingVertical: layout.rowVertical,
    },
    pressed: { opacity: 0.6 },
    middle: { flex: 1, minWidth: 0 },
    name: { fontSize: type.body, fontFamily: font.bold, color: colors.text },
    subtitle: { fontSize: type.caption, color: colors.textSecondary, marginTop: 2 },
    tick: {
      width: 24,
      height: 24,
      borderRadius: 12,
      borderWidth: 2,
      borderColor: colors.border,
      alignItems: "center",
      justifyContent: "center",
    },
  });
