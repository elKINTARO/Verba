import { Redirect } from "expo-router";
import { useState } from "react";
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";

import { ScreenTitle } from "@/components/ScreenTitle";
import { layout, radius, spacing, type, type ThemeColors, font } from "@/constants/theme";
import { useReviewTranslationReport, useTranslationReports } from "@/hooks/useAdmin";
import { useSession } from "@/hooks/useAuth";
import { useThemedStyles } from "@/hooks/useTheme";
import { languageName } from "@/i18n/languageNames";
import type { TFunc } from "@/i18n/strings";
import { useT, useUiLang } from "@/i18n/useT";
import { apiErrorText } from "@/services/api";
import type { TranslationReport } from "@/types/admin";

type Tab = "new" | "reviewed";

const TABS: { key: Tab; label: "reports_new" | "reports_reviewed" }[] = [
  { key: "new", label: "reports_new" },
  { key: "reviewed", label: "reports_reviewed" },
];

const STYLE_LABELS = {
  auto: "style_auto",
  business: "style_business",
  casual: "style_casual",
  blunt: "style_blunt",
  gentle: "style_gentle",
} as const;

export function pairLabel(report: TranslationReport, uiLang: string): string {
  return `${languageName(report.source_lang, uiLang)} → ${languageName(report.target_lang, uiLang)}`;
}

export function reportedOn(iso: string, lang: string): string {
  return new Date(iso).toLocaleDateString(lang, {
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export default function TranslationReportsScreen() {
  const t = useT();
  const uiLang = useUiLang();
  const styles = useThemedStyles(makeStyles);
  const { data: me } = useSession();
  const [tab, setTab] = useState<Tab>("new");
  const reports = useTranslationReports(tab);
  const review = useReviewTranslationReport();

  if (me && !me.is_admin) return <Redirect href="/(app)/settings" />;

  const error =
    apiErrorText(reports.error, t, "error_action_failed") ??
    apiErrorText(review.error, t, "error_action_failed");

  return (
    <View style={styles.screen}>
      <ScreenTitle title={t("admin_reports")} back />
      <ScrollView contentContainerStyle={styles.container}>
        <View style={styles.tabs}>
          {TABS.map((option) => {
            const active = tab === option.key;
            return (
              <Pressable
                key={option.key}
                testID={`reports-tab-${option.key}`}
                accessibilityRole="button"
                accessibilityState={{ selected: active }}
                onPress={() => setTab(option.key)}
                style={[styles.tab, active && styles.tabActive]}
              >
                <Text style={active ? styles.tabTextActive : styles.tabText}>
                  {t(option.label)}
                </Text>
              </Pressable>
            );
          })}
        </View>

        {error ? (
          <Text testID="reports-error" style={styles.error}>
            {error}
          </Text>
        ) : null}

        {reports.isLoading ? (
          <ActivityIndicator style={styles.loader} />
        ) : reports.data?.length ? (
          reports.data.map((report) => (
            <Card
              key={report.id}
              report={report}
              uiLang={uiLang}
              t={t}
              styles={styles}
              onReview={tab === "new" ? () => review.mutate(report.id) : undefined}
            />
          ))
        ) : (
          <Text testID="reports-empty" style={styles.empty}>
            {t("reports_empty")}
          </Text>
        )}
      </ScrollView>
    </View>
  );
}

type Styles = ReturnType<typeof makeStyles>;

function Card({
  report,
  uiLang,
  t,
  styles,
  onReview,
}: {
  report: TranslationReport;
  uiLang: string;
  t: TFunc;
  styles: Styles;
  onReview?: () => void;
}) {
  const styleKey = STYLE_LABELS[report.style as keyof typeof STYLE_LABELS];
  return (
    <View testID={`report-${report.id}`} style={styles.card}>
      <View style={styles.head}>
        <Text style={styles.pair}>{pairLabel(report, uiLang)}</Text>
        <Text style={styles.when}>{reportedOn(report.created_at, uiLang)}</Text>
      </View>
      {styleKey ? <Text style={styles.style}>{t(styleKey)}</Text> : null}

      <Text style={styles.label}>{t("report_original_label")}</Text>
      <Text selectable style={styles.text}>
        {report.original_text}
      </Text>

      <Text style={styles.label}>{t("report_translation_label")}</Text>
      <Text selectable style={styles.text}>
        {report.translated_text}
      </Text>

      {report.comment ? <Text style={styles.comment}>{report.comment}</Text> : null}

      {onReview ? (
        <Pressable
          testID={`review-${report.id}`}
          accessibilityRole="button"
          onPress={onReview}
          style={styles.review}
        >
          <Text style={styles.reviewText}>{t("action_mark_reviewed")}</Text>
        </Pressable>
      ) : null}
    </View>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    screen: { flex: 1, backgroundColor: colors.screen },
    container: { paddingHorizontal: layout.gutter, paddingBottom: layout.gutter },
    loader: { marginTop: spacing.xl },
    error: { color: colors.danger, fontSize: type.caption, marginBottom: spacing.md },
    empty: {
      fontSize: type.body,
      color: colors.textMuted,
      textAlign: "center",
      marginTop: spacing.xl,
    },

    tabs: {
      flexDirection: "row",
      gap: spacing.xs,
      backgroundColor: colors.field,
      borderRadius: radius.field,
      padding: spacing.xs,
      marginBottom: spacing.md,
    },
    tab: {
      flex: 1,
      paddingVertical: spacing.sm,
      borderRadius: radius.field - 4,
      alignItems: "center",
    },
    tabActive: { backgroundColor: colors.accent },
    tabText: { fontSize: type.caption, color: colors.textSecondary, fontFamily: font.bold },
    tabTextActive: { fontSize: type.caption, color: colors.onAccent, fontFamily: font.bold },

    card: {
      backgroundColor: colors.surface,
      borderRadius: radius.card,
      borderWidth: StyleSheet.hairlineWidth,
      borderColor: colors.hairline,
      padding: spacing.md,
      marginBottom: spacing.md,
    },
    head: { flexDirection: "row", alignItems: "center", justifyContent: "space-between" },
    pair: { fontSize: type.body, fontFamily: font.bold, color: colors.text },
    when: { fontSize: type.micro, color: colors.textMuted },
    style: { fontSize: type.caption, color: colors.textSecondary, marginTop: 2 },
    label: {
      fontSize: type.micro,
      color: colors.textMuted,
      letterSpacing: 0.6,
      marginTop: spacing.sm,
    },
    text: { fontSize: type.body, color: colors.text, marginTop: 2 },
    comment: {
      fontSize: type.body,
      color: colors.text,
      backgroundColor: colors.field,
      borderRadius: radius.field,
      padding: spacing.sm,
      marginTop: spacing.md,
    },
    review: {
      marginTop: spacing.md,
      paddingVertical: layout.cardRow,
      borderRadius: radius.field,
      backgroundColor: colors.field,
      alignItems: "center",
    },
    reviewText: { fontSize: type.body, fontFamily: font.bold, color: colors.text },
  });
