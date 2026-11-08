import Ionicons from "@expo/vector-icons/Ionicons";
import { Modal, Platform, Pressable, StyleSheet, Text, View } from "react-native";

import { attachTiles, overlay, radius, spacing, type, type AttachTile, type ThemeColors, font } from "@/constants/theme";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";
import type { TKey } from "@/i18n/strings";
import { useT } from "@/i18n/useT";

type Tile = {
  key: AttachTile;
  label: TKey;
  icon: keyof typeof Ionicons.glyphMap;
  onPress: () => void;
};

export function AttachSheet({
  visible,
  onClose,
  onFile,
  onGallery,
  onCamera,
}: {
  visible: boolean;
  onClose: () => void;
  onFile: () => void;
  onGallery: () => void;
  onCamera: () => void;
}) {
  const t = useT();
  const { scheme } = useTheme();
  const styles = useThemedStyles(makeStyles);
  const tints = attachTiles[scheme === "dark" ? "dark" : "light"];

  const tiles: Tile[] = [
    { key: "file", label: "attach_file", icon: "document-outline", onPress: onFile },
    { key: "gallery", label: "attach_gallery", icon: "images-outline", onPress: onGallery },
    ...(Platform.OS === "web"
      ? []
      : [
          {
            key: "camera" as const,
            label: "attach_camera" as const,
            icon: "camera-outline" as const,
            onPress: onCamera,
          },
        ]),
  ];

  return (
    <Modal visible={visible} transparent animationType="fade" onRequestClose={onClose}>
      <Pressable style={styles.backdrop} onPress={onClose}>
        <Pressable style={styles.sheet} onPress={() => {}}>
          <Text style={styles.title}>{t("attach_action")}</Text>

          <View style={styles.row}>
            {tiles.map((tile) => (
              <Pressable
                key={tile.key}
                testID={`attach-${tile.key}`}
                onPress={tile.onPress}
                accessibilityLabel={t(tile.label)}
                style={styles.tile}
              >
                <View style={[styles.badge, { backgroundColor: tints[tile.key].bg }]}>
                  <Ionicons name={tile.icon} size={26} color={tints[tile.key].icon} />
                </View>
                <Text style={styles.label}>{t(tile.label)}</Text>
              </Pressable>
            ))}
          </View>
        </Pressable>
      </Pressable>
    </Modal>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    backdrop: { flex: 1, backgroundColor: overlay.sheet, justifyContent: "flex-end" },
    sheet: {
      backgroundColor: colors.surface,
      borderTopLeftRadius: 20,
      borderTopRightRadius: 20,
      paddingHorizontal: spacing.lg,
      paddingTop: spacing.lg,
      paddingBottom: spacing.xl,
    },
    title: {
      fontSize: type.micro,
      fontFamily: font.bold,
      letterSpacing: 1,
      textTransform: "uppercase",
      color: colors.textMuted,
      marginBottom: spacing.md,
    },
    row: { flexDirection: "row", justifyContent: "space-around" },
    tile: { alignItems: "center", gap: spacing.sm, flex: 1 },
    badge: {
      width: 64,
      height: 64,
      borderRadius: radius.button,
      alignItems: "center",
      justifyContent: "center",
    },
    label: { fontSize: type.caption, fontFamily: font.regular, color: colors.text },
  });
