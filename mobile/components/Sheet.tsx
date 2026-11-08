import type { ReactNode } from "react";
import { Modal, Pressable, StyleSheet, Text, View } from "react-native";

import {
  control,
  font,
  layout,
  overlay,
  radius,
  spacing,
  type,
  type ThemeColors,
} from "@/constants/theme";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { useThemedStyles } from "@/hooks/useTheme";
import { RTL_LAYOUT } from "@/services/layoutDirection";

type Props = {
  visible: boolean;
  title?: string;
  heading?: "label" | "plain";
  onClose: () => void;
  children: ReactNode;
};

export function Sheet({ visible, title, heading = "label", onClose, children }: Props) {
  const styles = useThemedStyles(makeStyles);
  const insets = useSafeAreaInsets();
  return (
    <Modal visible={visible} transparent animationType="fade" onRequestClose={onClose}>
      <Pressable style={styles.backdrop} onPress={onClose} testID="sheet-backdrop">
        <Pressable
          style={[styles.sheet, { paddingBottom: Math.max(spacing.xl, insets.bottom + spacing.md) }]}
          onPress={() => {}}
          testID="sheet"
        >
          <View style={styles.handle} testID="sheet-handle" />
          {title ? (
            <Text
              style={
                heading === "plain"
                  ? styles.titlePlain
                  : [styles.title, !RTL_LAYOUT && styles.titleCaps]
              }
            >
              {title}
            </Text>
          ) : null}
          {children}
        </Pressable>
      </Pressable>
    </Modal>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    backdrop: { flex: 1, backgroundColor: overlay.sheet, justifyContent: "flex-end" },
    sheet: {
      backgroundColor: colors.screen,
      borderTopStartRadius: radius.sheet,
      borderTopEndRadius: radius.sheet,
      paddingHorizontal: layout.gutter,
      paddingTop: spacing.sm + spacing.xs,
    },
    handle: {
      alignSelf: "center",
      width: control.handleWidth,
      height: control.handleHeight,
      borderRadius: control.handleHeight / 2,
      backgroundColor: colors.ring,
      marginBottom: spacing.md,
    },
    title: {
      fontSize: type.micro,
      fontFamily: font.extraBold,
      color: colors.textMuted,
      marginBottom: spacing.sm,
    },
    titlePlain: {
      fontSize: type.body,
      fontFamily: font.bold,
      color: colors.text,
      marginBottom: spacing.sm,
    },
    titleCaps: { letterSpacing: 1.1, textTransform: "uppercase" },
  });
