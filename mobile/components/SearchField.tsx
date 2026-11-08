import Ionicons from "@expo/vector-icons/Ionicons";
import { useState } from "react";
import { Pressable, StyleSheet, TextInput, View } from "react-native";

import { Icon } from "@/components/Icon";
import { control, font, layout, radius, spacing, type, type ThemeColors } from "@/constants/theme";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";
import { useT } from "@/i18n/useT";

export function SearchField({
  value,
  onChangeText,
  placeholder,
  testID,
  maxLength,
}: {
  value: string;
  onChangeText: (text: string) => void;
  placeholder: string;
  testID: string;
  maxLength?: number;
}) {
  const [focused, setFocused] = useState(false);
  const t = useT();
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);

  return (
    <View testID={`${testID}-field`} style={[styles.wrap, focused && styles.wrapFocused]}>
      <Icon name="search" size={17} color={colors.textSecondary} />
      <TextInput
        testID={testID}
        style={styles.input}
        value={value}
        onChangeText={onChangeText}
        maxLength={maxLength}
        placeholder={placeholder}
        placeholderTextColor={colors.textMuted}
        autoCorrect={false}
        returnKeyType="search"
        onFocus={() => setFocused(true)}
        onBlur={() => setFocused(false)}
      />
      {value ? (
        <Pressable
          testID={`${testID}-clear`}
          onPress={() => onChangeText("")}
          hitSlop={10}
          accessibilityLabel={t("action_cancel")}
        >
          <Ionicons name="close-circle" size={18} color={colors.textMuted} />
        </Pressable>
      ) : null}
    </View>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    wrap: {
      flexDirection: "row",
      alignItems: "center",
      gap: spacing.sm,
      marginHorizontal: layout.gutter,
      paddingHorizontal: spacing.sm + spacing.xs,
      borderRadius: radius.field,
      backgroundColor: colors.field,
      borderWidth: 1,
      borderColor: "transparent",
    },
    wrapFocused: { borderColor: colors.accent },
    input: {
      flex: 1,
      minWidth: 0,
      height: control.height,
      fontSize: type.body,
      fontFamily: font.regular,
      color: colors.text,
      outlineWidth: 0,
    },
  });
