import { StyleSheet, View } from "react-native";

import { RowFrame } from "@/components/RowFrame";
import { RowTile } from "@/components/RowTile";
import type { IconName } from "@/constants/icons.generated";
import { toggle, type ThemeColors } from "@/constants/theme";
import { useThemedStyles } from "@/hooks/useTheme";

type Props = { label: string; hint?: string; value: boolean; onValueChange: (value: boolean) => void; testID?: string; icon?: IconName; flat?: boolean };

export function ToggleRow({ label, hint, value, onValueChange, testID, icon, flat = false }: Props) {
  const styles = useThemedStyles(makeStyles);
  return (
    <RowFrame
      label={label}
      hint={hint}
      onPress={() => onValueChange(!value)}
      role="switch"
      selected={value}
      testID={testID}
      flat={flat}
      leading={icon ? <RowTile icon={icon} round={flat} /> : null}
      trailing={
        <View style={[styles.track, value && styles.trackOn]} testID="toggle-track">
          <View style={styles.knob} testID="toggle-knob" />
        </View>
      }
    />
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    track: {
      width: toggle.width,
      height: toggle.height,
      borderRadius: toggle.height / 2,
      padding: toggle.inset,
      justifyContent: "center",
      alignItems: "flex-start",
      direction: "ltr",
      backgroundColor: colors.switchOff,
    },
    trackOn: { alignItems: "flex-end", backgroundColor: colors.switchOn },
    knob: {
      width: toggle.knob,
      height: toggle.knob,
      borderRadius: toggle.knob / 2,
      backgroundColor: colors.switchKnob,
    },
  });
