import { StyleSheet, View } from "react-native";

import { Icon } from "@/components/Icon";
import type { IconName } from "@/constants/icons.generated";
import { radius, tile, type ThemeColors } from "@/constants/theme";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";

type Props = { icon: IconName; danger?: boolean; round?: boolean };

export function RowTile({ icon, danger = false, round = false }: Props) {
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);
  return (
    <View
      style={[styles.tile, round && styles.round, danger && styles.danger]}
      testID="settings-row-tile"
    >
      <Icon
        name={icon}
        size={round ? tile.flatRowIcon : tile.rowIcon}
        color={danger ? colors.danger : colors.accent}
      />
    </View>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    tile: {
      width: tile.row,
      height: tile.row,
      borderRadius: radius.tile,
      backgroundColor: colors.accentSoft,
      alignItems: "center",
      justifyContent: "center",
    },
    round: { width: tile.flatRow, height: tile.flatRow, borderRadius: tile.flatRow / 2 },
    danger: { backgroundColor: colors.dangerSoft },
  });
