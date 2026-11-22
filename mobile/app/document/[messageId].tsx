import { LinearGradient } from "expo-linear-gradient";
import { Stack, useLocalSearchParams } from "expo-router";
import { useEffect, useRef, useState } from "react";
import { Animated, Easing, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { FILE_REFUSALS, PERMANENT_REFUSALS, formatBytes } from "@/components/AttachmentView";
import { Icon } from "@/components/Icon";
import { OnboardingBackdrop } from "@/components/OnboardingBackdrop";
import { PrimaryButton } from "@/components/PrimaryButton";
import { ScreenTitle } from "@/components/ScreenTitle";
import { font, layout, radius, spacing, type, type ThemeColors } from "@/constants/theme";
import { useSession } from "@/hooks/useAuth";
import { useCachedMessage } from "@/hooks/useCachedMessage";
import { useDocumentTranslation } from "@/hooks/useDocumentTranslation";
import { useGoBack } from "@/hooks/useGoBack";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";
import { languageName } from "@/i18n/languageNames";
import { useT, useUiLang } from "@/i18n/useT";
import { apiErrorText } from "@/services/api";
import { shareAttachment, shareTranslation } from "@/services/attachments";
import { reportError } from "@/services/errorReporting";

const FILE_TILE_WIDTH = 52;
const FILE_TILE_HEIGHT = 60;
const BAR_HEIGHT = 12;
const SWEEP_MS = 1400;
const NOTE_LINE = 20;

// One document and where its translation stands. The server reports a state, not
// a page count, so a translation in progress shows a sweep rather than a percentage.
export default function DocumentScreen() {
  const { messageId, chatId } = useLocalSearchParams<{ messageId: string; chatId: string }>();
  const t = useT();
  const uiLang = useUiLang();
  const insets = useSafeAreaInsets();
  const goBack = useGoBack();
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);
  const message = useCachedMessage(chatId, messageId);
  const ask = useDocumentTranslation(chatId);
  const { data: me } = useSession();
  const [openFailed, setOpenFailed] = useState(false);

  const attachment = message?.attachment ?? null;
  const translation = attachment?.translation ?? null;
  const status = ask.isPending ? "pending" : translation?.status ?? null;
  const refusal = translation?.failure ?? "";
  const target = translation?.target_lang ?? me?.reading_language ?? uiLang;
  const canRetry = status === null || (status === "failed" && !PERMANENT_REFUSALS.has(refusal));

  const open = (opener: () => Promise<void>, kind: string) => {
    setOpenFailed(false);
    opener().catch((error) => {
      reportError(error, { kind });
      setOpenFailed(true);
    });
  };

  const error =
    apiErrorText(ask.error, t, "doc_failed_retry") ?? (openFailed ? t("error_network") : null);

  return (
    <View style={styles.screen}>
      <Stack.Screen options={{ headerShown: false }} />
      <OnboardingBackdrop />
      <ScreenTitle title={t("doc_title")} onClose={goBack} />

      {attachment ? (
        <>
          <ScrollView contentContainerStyle={styles.body}>
            <View style={styles.card}>
              <View style={styles.fileRow}>
                <View style={styles.fileTile}>
                  <LinearGradient
                    colors={[colors.chip, colors.lensSky]}
                    start={{ x: 0.2, y: 0 }}
                    end={{ x: 0.8, y: 1 }}
                    style={styles.fill}
                  />
                  <Text style={styles.fileKind}>{extensionOf(attachment.file_name)}</Text>
                </View>
                <View style={styles.fileText}>
                  <Text testID="document-name" style={styles.fileName} numberOfLines={1}>
                    {attachment.file_name}
                  </Text>
                  <Text style={styles.fileMeta}>{formatBytes(attachment.size_bytes, t)}</Text>
                </View>
              </View>
            </View>

            <View style={[styles.card, styles.statusCard]}>
              <View style={styles.statusRow}>
                <View style={styles.target}>
                  <View style={styles.tag}>
                    <LinearGradient
                      colors={[colors.lensSky, colors.lensSand]}
                      start={{ x: 0, y: 0 }}
                      end={{ x: 1, y: 1 }}
                      style={styles.fill}
                    />
                    <Text style={styles.tagText}>{target.toUpperCase()}</Text>
                  </View>
                  <Text style={styles.targetName}>
                    {capitalised(languageName(target, uiLang))}
                  </Text>
                </View>
                {status === "pending" ? (
                  <Text testID="document-status" style={styles.statusLink}>
                    {t("doc_translating")}
                  </Text>
                ) : status === "done" ? (
                  <Text testID="document-status" style={styles.statusDone}>
                    {t("doc_ready")}
                  </Text>
                ) : null}
              </View>
              {status === "pending" || status === "done" ? (
                <Progress done={status === "done"} styles={styles} />
              ) : null}
              {status === "failed" ? (
                <Text testID="document-failed" style={styles.failed}>
                  {t(FILE_REFUSALS[refusal] ?? "doc_failed_retry")}
                </Text>
              ) : null}
            </View>

            <View style={styles.note}>
              <LinearGradient
                colors={[colors.selectFrom, colors.selectTo]}
                start={{ x: 0, y: 0 }}
                end={{ x: 1, y: 0.3 }}
                style={styles.fill}
              />
              <Text style={styles.noteText}>{t("doc_note")}</Text>
            </View>

            {error ? (
              <Text testID="document-error" style={styles.error}>
                {error}
              </Text>
            ) : null}
          </ScrollView>

          <View style={[styles.footer, { paddingBottom: insets.bottom + spacing.lg }]}>
            {canRetry ? (
              <PrimaryButton
                testID="document-translate"
                title={t("doc_translate")}
                onPress={() => ask.mutate({ messageId, attachmentId: attachment.id })}
              />
            ) : status === "pending" || status === "done" ? (
              <PrimaryButton
                testID="document-open-translation"
                title={t("doc_open_translation")}
                disabled={status !== "done"}
                onPress={() => open(() => shareTranslation(attachment), "document_translation_open")}
              />
            ) : null}
            <Pressable
              testID="document-open-original"
              accessibilityRole="button"
              hitSlop={8}
              style={styles.link}
              onPress={() => open(() => shareAttachment(attachment), "attachment_share")}
            >
              <Text style={styles.linkText}>{t("doc_open_original")}</Text>
            </Pressable>
          </View>
        </>
      ) : null}
    </View>
  );
}

type Styles = ReturnType<typeof makeStyles>;

function Progress({ done, styles }: { done: boolean; styles: Styles }) {
  const { colors } = useTheme();
  const sweep = useRef(new Animated.Value(0)).current;
  const [width, setWidth] = useState(0);

  useEffect(() => {
    if (done) return;
    const loop = Animated.loop(
      Animated.timing(sweep, {
        toValue: 1,
        duration: SWEEP_MS,
        easing: Easing.inOut(Easing.ease),
        useNativeDriver: true,
      }),
    );
    loop.start();
    return () => loop.stop();
  }, [done, sweep]);

  const fill = (
    <LinearGradient
      colors={[colors.lensSky, colors.lensSand]}
      start={{ x: 0, y: 0 }}
      end={{ x: 1, y: 0 }}
      style={styles.fill}
    />
  );

  return (
    <View
      testID="document-progress"
      accessibilityRole="progressbar"
      accessibilityState={{ busy: !done }}
      style={styles.track}
      onLayout={(event) => setWidth(event.nativeEvent.layout.width)}
    >
      {done ? (
        <View style={styles.full}>{fill}</View>
      ) : (
        <Animated.View
          style={[
            styles.runner,
            {
              transform: [
                {
                  translateX: sweep.interpolate({
                    inputRange: [0, 1],
                    outputRange: [-width * 0.45, width],
                  }),
                },
              ],
            },
          ]}
        >
          {fill}
        </Animated.View>
      )}
    </View>
  );
}

function extensionOf(name: string): string {
  const dot = name.lastIndexOf(".");
  return dot > 0 ? name.slice(dot + 1, dot + 5).toUpperCase() : "FILE";
}

function capitalised(name: string): string {
  return name.charAt(0).toLocaleUpperCase() + name.slice(1);
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    screen: { flex: 1, backgroundColor: colors.screen },
    fill: { ...StyleSheet.absoluteFill, zIndex: -1 },
    body: {
      width: "100%",
      maxWidth: 560,
      alignSelf: "center",
      padding: spacing.md,
      paddingTop: spacing.sm + spacing.xs,
      gap: spacing.sm + 6,
    },
    card: {
      padding: spacing.md,
      borderRadius: radius.option,
      backgroundColor: colors.surface,
      borderWidth: StyleSheet.hairlineWidth,
      borderColor: colors.hairline,
    },
    fileRow: { flexDirection: "row", alignItems: "center", gap: spacing.sm + 6 },
    fileTile: {
      width: FILE_TILE_WIDTH,
      height: FILE_TILE_HEIGHT,
      borderRadius: radius.optionTile - 2,
      alignItems: "center",
      justifyContent: "center",
      overflow: "hidden",
      zIndex: 0,
    },
    fileKind: { fontSize: type.micro, fontFamily: font.extraBold, color: colors.onLens },
    fileText: { flex: 1, minWidth: 0 },
    fileName: { fontSize: type.body, fontFamily: font.extraBold, color: colors.text },
    fileMeta: { fontSize: type.caption, fontFamily: font.regular, color: colors.textSecondary },

    statusCard: { padding: spacing.md + spacing.xs, gap: spacing.sm + 6 },
    statusRow: { flexDirection: "row", alignItems: "center", gap: spacing.sm },
    target: { flex: 1, flexDirection: "row", alignItems: "center", gap: spacing.sm },
    tag: {
      borderRadius: radius.check,
      paddingHorizontal: spacing.xs + 3,
      paddingVertical: 3,
      overflow: "hidden",
      zIndex: 0,
    },
    tagText: { fontSize: type.micro, fontFamily: font.extraBold, color: colors.onLens },
    targetName: { fontSize: type.caption, fontFamily: font.bold, color: colors.textSecondary },
    statusLink: { fontSize: type.caption, fontFamily: font.extraBold, color: colors.link },
    statusDone: { fontSize: type.caption, fontFamily: font.extraBold, color: colors.text },
    track: {
      height: BAR_HEIGHT,
      borderRadius: BAR_HEIGHT / 2,
      backgroundColor: colors.field,
      overflow: "hidden",
    },
    full: { flex: 1, borderRadius: BAR_HEIGHT / 2, overflow: "hidden", zIndex: 0 },
    runner: {
      position: "absolute",
      top: 0,
      bottom: 0,
      width: "45%",
      borderRadius: BAR_HEIGHT / 2,
      overflow: "hidden",
      zIndex: 0,
    },
    failed: { fontSize: type.caption, fontFamily: font.regular, color: colors.textSecondary },

    note: {
      padding: spacing.md,
      paddingHorizontal: spacing.md + 2,
      borderRadius: radius.option,
      overflow: "hidden",
      zIndex: 0,
    },
    noteText: {
      fontSize: type.caption,
      lineHeight: NOTE_LINE,
      fontFamily: font.regular,
      color: colors.text,
    },
    error: { fontSize: type.caption, color: colors.danger, marginHorizontal: spacing.xs },

    footer: {
      width: "100%",
      maxWidth: 560,
      alignSelf: "center",
      paddingHorizontal: layout.gutter + spacing.xs,
      gap: spacing.sm,
    },
    link: { alignSelf: "center", paddingVertical: spacing.sm + 2 },
    linkText: { fontSize: type.small, fontFamily: font.extraBold, color: colors.link },
  });
