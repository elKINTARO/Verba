import { StyleSheet, Text } from "react-native";

import { Icon } from "@/components/Icon";
import { RowFrame, type RowTone } from "@/components/RowFrame";
import { RowTile } from "@/components/RowTile";
import type { IconName } from "@/constants/icons.generated";
import { font, type, type ThemeColors } from "@/constants/theme";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";
import { MIRROR_ICONS } from "@/services/layoutDirection";

type Props = {
  icon?: IconName;
  label: string;
  hint?: string;
  value?: string;
  valueTestID?: string;
  tone?: RowTone;
  onPress?: () => void;
  testID?: string;
  flat?: boolean;
  chevron?: boolean;
};

export function SettingsRow({
  icon,
  label,
  hint,
  value,
  valueTestID,
  tone = "default",
  onPress,
  testID,
  flat = false,
  chevron = true,
}: Props) {
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);
  const danger = tone === "danger";
  return (
    <RowFrame
      label={label}
      hint={hint}
      tone={tone}
      onPress={onPress}
      role="button"
      testID={testID}
      flat={flat}
      leading={icon ? <RowTile icon={icon} danger={danger} round={flat} /> : null}
      trailing={
        onPress ? (
          <>
            {value ? (
              <Text style={styles.value} testID={valueTestID}>
                {value}
              </Text>
            ) : null}
            {chevron ? (
              <Icon name="chevron-right" size={18} color={colors.textMuted} mirror={MIRROR_ICONS} />
            ) : null}
          </>
        ) : value ? (
          <Text style={styles.value} testID={valueTestID}>
            {value}
          </Text>
        ) : null
      }
    />
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    value: { fontSize: type.caption, fontFamily: font.regular, color: colors.textSecondary },
  });
