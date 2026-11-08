import Ionicons from "@expo/vector-icons/Ionicons";
import { Stack, useLocalSearchParams } from "expo-router";
import { useState } from "react";
import {
  ActivityIndicator,
  Image,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { spacing, type, viewer } from "@/constants/theme";
import { useAttachmentSource } from "@/hooks/useAttachmentSource";
import { useGoBack } from "@/hooks/useGoBack";
import { useT } from "@/i18n/useT";
import { shareAttachment } from "@/services/attachments";
import { reportError } from "@/services/errorReporting";

const MAX_ZOOM = 5;

export default function AttachmentScreen() {
  const { id, name, type: contentType } = useLocalSearchParams<{
    id: string;
    name?: string;
    type?: string;
  }>();
  const t = useT();
  const insets = useSafeAreaInsets();
  const goBack = useGoBack();
  const source = useAttachmentSource(id);
  const [broken, setBroken] = useState(false);
  const [busy, setBusy] = useState(false);
  const [zoomed, setZoomed] = useState(false);
  const [shareFailed, setShareFailed] = useState(false);

  const share = async () => {
    setBusy(true);
    setShareFailed(false);
    try {
      await shareAttachment({
        id,
        file_name: name || "photo.jpg",
        content_type: contentType || "image/jpeg",
      });
    } catch (error) {
      if (__DEV__) console.warn("sharing an attachment failed:", error);
      reportError(error, { kind: "attachment_share" });
      setShareFailed(true);
    } finally {
      setBusy(false);
    }
  };

  return (
    <View style={styles.screen}>
      <Stack.Screen options={{ headerShown: false }} />

      <ScrollView
        testID="image-zoom"
        style={styles.flex}
        contentContainerStyle={styles.flexGrow}
        minimumZoomScale={1}
        maximumZoomScale={MAX_ZOOM}
        centerContent
        showsHorizontalScrollIndicator={false}
        showsVerticalScrollIndicator={false}
        scrollEventThrottle={100}
        onScroll={(event) => setZoomed((event.nativeEvent.zoomScale ?? 1) > 1.01)}
      >
        <Pressable style={styles.stage} onPress={zoomed ? undefined : goBack}>
          {broken ? (
            <Text style={styles.failed}>{t("attach_show_failed")}</Text>
          ) : source ? (
            <Image
              testID="full-image"
              source={source}
              style={styles.image}
              resizeMode="contain"
              onError={() => setBroken(true)}
            />
          ) : (
            <ActivityIndicator color={viewer.onBackdrop} />
          )}
        </Pressable>
      </ScrollView>

      {shareFailed ? (
        <Text
          testID="share-failed"
          style={[styles.notice, { bottom: insets.bottom + spacing.lg }]}
        >
          {t("error_action_failed")}
        </Text>
      ) : null}

      <View style={[styles.bar, { paddingTop: insets.top + spacing.sm }]}>
        <Pressable
          testID="close-attachment"
          onPress={goBack}
          hitSlop={12}
          accessibilityLabel={t("action_back")}
          style={styles.button}
        >
          <Ionicons name="close" size={26} color={viewer.onBackdrop} />
        </Pressable>

        <Pressable
          testID="share-attachment"
          onPress={() => void share()}
          disabled={busy}
          hitSlop={12}
          accessibilityLabel={t("action_share")}
          style={[styles.button, busy && styles.busy]}
        >
          <Ionicons name="share-outline" size={24} color={viewer.onBackdrop} />
        </Pressable>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: viewer.backdrop },
  flex: { flex: 1 },
  flexGrow: { flexGrow: 1 },
  stage: { flex: 1, alignItems: "center", justifyContent: "center" },
  image: { width: "100%", height: "100%" },
  failed: { color: viewer.onBackdrop, fontSize: type.body },
  bar: {
    position: "absolute",
    top: 0,
    start: 0,
    end: 0,
    flexDirection: "row",
    justifyContent: "space-between",
    paddingHorizontal: spacing.md,
    paddingBottom: spacing.sm,
  },
  button: {
    width: 44,
    height: 44,
    borderRadius: 22,
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: viewer.scrim,
  },
  busy: { opacity: 0.4 },
  notice: {
    position: "absolute",
    alignSelf: "center",
    color: viewer.onBackdrop,
    backgroundColor: viewer.scrim,
    fontSize: type.caption,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
    borderRadius: spacing.md,
    overflow: "hidden",
  },
});
