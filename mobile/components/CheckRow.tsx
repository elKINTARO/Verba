import { Ionicons } from "@expo/vector-icons";
import type { ReactNode } from "react";
import { StyleSheet, View } from "react-native";

import { RowFrame } from "@/components/RowFrame";
import { control, radius, type ThemeColors } from "@/constants/theme";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";

type Props = { label: string; hint?: string; checked: boolean; onPress: () => void; testID?: string; leading?: ReactNode };

export function CheckRow({ label, hint, checked, onPress, testID, leading }: Props) {
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);
  return (
    <RowFrame
      label={label}
      hint={hint}
      onPress={onPress}
      role="checkbox"
      selected={checked}
      testID={testID}
      leading={leading}
      trailing={
        <View style={[styles.box, checked && styles.boxChecked]} testID="check-box">
          {checked ? <Ionicons name="checkmark" size={control.mark - 8} color={colors.onAccent} /> : null}
        </View>
      }
    />
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    box: {
      width: control.mark,
      height: control.mark,
      borderRadius: radius.check,
      borderWidth: 2,
      borderColor: colors.ring,
      alignItems: "center",
      justifyContent: "center",
    },
    boxChecked: { backgroundColor: colors.accent, borderColor: colors.accent },
  });
