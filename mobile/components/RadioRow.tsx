import type { ReactNode } from "react";
import { StyleSheet, View } from "react-native";

import { RowFrame } from "@/components/RowFrame";
import { control, type ThemeColors } from "@/constants/theme";
import { useThemedStyles } from "@/hooks/useTheme";

type Props = { label: string; hint?: string; selected: boolean; onPress: () => void; testID?: string; leading?: ReactNode };

export function RadioRow({ label, hint, selected, onPress, testID, leading }: Props) {
  const styles = useThemedStyles(makeStyles);
  return (
    <RowFrame
      label={label}
      hint={hint}
      onPress={onPress}
      role="radio"
      selected={selected}
      testID={testID}
      leading={leading}
      trailing={
        <View style={[styles.ring, selected && styles.ringSelected]} testID="radio-ring">
          {selected ? <View style={styles.dot} testID="radio-dot" /> : null}
        </View>
      }
    />
  );
}

const DOT = control.mark / 2;

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    ring: {
      width: control.mark,
      height: control.mark,
      borderRadius: control.mark / 2,
      borderWidth: 2,
      borderColor: colors.ring,
      alignItems: "center",
      justifyContent: "center",
    },
    ringSelected: { borderColor: colors.accent },
    dot: { width: DOT, height: DOT, borderRadius: DOT / 2, backgroundColor: colors.accent },
  });
