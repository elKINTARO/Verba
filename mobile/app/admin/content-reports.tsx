import { Redirect } from "expo-router";
import { useState } from "react";
import {
  ActivityIndicator,
  Linking,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";

import { reportedOn } from "@/app/admin/translation-reports";
import { ScreenTitle } from "@/components/ScreenTitle";
import { layout, radius, spacing, type, type ThemeColors, font } from "@/constants/theme";
import {
  useActOnContentReport,
  useContentReportFile,
  useContentReports,
} from "@/hooks/useAdmin";
import { useSession } from "@/hooks/useAuth";
import { useConfirm } from "@/hooks/useConfirm";
import { useThemedStyles } from "@/hooks/useTheme";
import type { TFunc, TKey } from "@/i18n/strings";
import { useT, useUiLang } from "@/i18n/useT";
import { ApiError, apiErrorText } from "@/services/api";
import type { ContentReport, ReportedLine } from "@/types/admin";

type Tab = "new" | "reviewed";

const TABS: { key: Tab; label: "reports_new" | "reports_reviewed" }[] = [
  { key: "new", label: "reports_new" },
  { key: "reviewed", label: "reports_reviewed" },
];

const REASON_LABELS: Record<string, TKey> = {
  spam: "reason_spam",
  harassment: "reason_harassment",
  threat: "reason_threat",
  hate: "reason_hate",
  sexual: "reason_sexual",
  other: "reason_other",
};

const STATUS_LABELS: Record<string, TKey> = {
  dismissed: "content_status_dismissed",
  removed: "content_status_removed",
  banned: "content_status_banned",
};

export default function ContentReportsScreen() {
  const t = useT();
  const uiLang = useUiLang();
  const styles = useThemedStyles(makeStyles);
  const confirm = useConfirm();
  const { data: me } = useSession();
  const [tab, setTab] = useState<Tab>("new");
  const reports = useContentReports(tab);
  const act = useActOnContentReport();
  const file = useContentReportFile();

  if (me && !me.is_admin) return <Redirect href="/(app)/settings" />;

  const actError =
    act.error instanceof ApiError && act.error.status === 409
      ? t("content_report_conflict")
      : apiErrorText(act.error, t, "error_action_failed");
  const error =
    apiErrorText(reports.error, t, "error_action_failed") ??
    actError ??
    apiErrorText(file.error, t, "error_action_failed");

  const switchTab = (next: Tab) => {
    act.reset();
    file.reset();
    setTab(next);
  };

  const openFile = (reportId: string) =>
    file.mutate(reportId, { onSuccess: ({ url }) => void Linking.openURL(url) });

  return (
    <View style={styles.screen}>
      <ScreenTitle title={t("admin_content_reports")} back />
      <ScrollView contentContainerStyle={styles.container}>
        <View style={styles.tabs}>
          {TABS.map((option) => {
            const active = tab === option.key;
            return (
              <Pressable
                key={option.key}
                testID={`content-tab-${option.key}`}
                accessibilityRole="button"
                accessibilityState={{ selected: active }}
                onPress={() => switchTab(option.key)}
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
          <Text testID="content-error" style={styles.error}>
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
              busy={act.isPending}
              fileBusy={file.isPending}
              onOpenFile={() => openFile(report.id)}
              onAct={(action) => act.mutate({ reportId: report.id, action })}
              onBan={() =>
                confirm(
                  t("content_report_ban_confirm").replace("{name}", () => report.reported_name),
                  () => act.mutate({ reportId: report.id, action: "ban" }),
                  "content_report_ban",
                )
              }
            />
          ))
        ) : (
          <Text testID="content-empty" style={styles.empty}>
            {t("reports_empty")}
          </Text>
        )}
      </ScrollView>
    </View>
  );
}

type Styles = ReturnType<typeof makeStyles>;

function Line({
  line,
  uiLang,
  styles,
  marked = false,
}: {
  line: ReportedLine;
  uiLang: string;
  styles: Styles;
  marked?: boolean;
}) {
  return (
    <View testID={marked ? "reported-message" : "context-line"} style={[styles.line, marked && styles.marked]}>
      <Text style={styles.lineHead}>
        {line.sender} · {reportedOn(line.sent_at, uiLang)}
      </Text>
      <Text selectable style={styles.text}>
        {line.original_text}
      </Text>
      {line.translated_text ? (
        <Text selectable style={styles.translated}>
          {line.translated_text}
        </Text>
      ) : null}
    </View>
  );
}

function Card({
  report,
  uiLang,
  t,
  styles,
  busy,
  fileBusy,
  onOpenFile,
  onAct,
  onBan,
}: {
  report: ContentReport;
  uiLang: string;
  t: TFunc;
  styles: Styles;
  busy: boolean;
  fileBusy: boolean;
  onOpenFile: () => void;
  onAct: (action: "dismiss" | "remove" | "unban") => void;
  onBan: () => void;
}) {
  const reason = REASON_LABELS[report.reason];
  const status = STATUS_LABELS[report.status];
  const open = report.status === "open";
  return (
    <View testID={`content-report-${report.id}`} style={styles.card}>
      <View style={styles.head}>
        <Text style={styles.reason}>{reason ? t(reason) : report.reason}</Text>
        <Text style={styles.when}>{reportedOn(report.created_at, uiLang)}</Text>
      </View>
      <Text style={styles.people}>
        {report.reporter_name} → {report.reported_name}
      </Text>
      {report.comment ? <Text style={styles.comment}>{report.comment}</Text> : null}

      {report.context.map((line, index) => (
        <Line key={index} line={line} uiLang={uiLang} styles={styles} />
      ))}
      <Line line={report.message} uiLang={uiLang} styles={styles} marked />

      {report.attachment && report.file_available ? (
        <Pressable
          testID={`content-file-${report.id}`}
          accessibilityRole="button"
          disabled={fileBusy}
          onPress={onOpenFile}
          style={[styles.secondary, fileBusy && styles.busy]}
        >
          <Text style={styles.secondaryText}>
            {t("content_report_open_file")} · {report.attachment.file_name}
          </Text>
        </Pressable>
      ) : null}

      {open ? (
        <>
          <Pressable
            testID={`content-dismiss-${report.id}`}
            accessibilityRole="button"
            disabled={busy}
            onPress={() => onAct("dismiss")}
            style={[styles.secondary, busy && styles.busy]}
          >
            <Text style={styles.secondaryText}>{t("content_report_dismiss")}</Text>
          </Pressable>
          <Pressable
            testID={`content-remove-${report.id}`}
            accessibilityRole="button"
            disabled={busy}
            onPress={() => onAct("remove")}
            style={[styles.secondary, busy && styles.busy]}
          >
            <Text style={styles.dangerText}>{t("content_report_remove")}</Text>
          </Pressable>
          {report.author_banned ? null : (
            <Pressable
              testID={`content-ban-${report.id}`}
              accessibilityRole="button"
              disabled={busy}
              onPress={onBan}
              style={[styles.danger, busy && styles.busy]}
            >
              <Text style={styles.dangerButtonText}>{t("content_report_ban")}</Text>
            </Pressable>
          )}
        </>
      ) : (
        <>
          {status ? <Text style={styles.status}>{t(status)}</Text> : null}
          {report.can_unban ? (
            <Pressable
              testID={`content-unban-${report.id}`}
              accessibilityRole="button"
              disabled={busy}
              onPress={() => onAct("unban")}
              style={[styles.secondary, busy && styles.busy]}
            >
              <Text style={styles.secondaryText}>{t("content_report_unban")}</Text>
            </Pressable>
          ) : null}
        </>
      )}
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
    reason: { fontSize: type.body, fontFamily: font.bold, color: colors.text },
    when: { fontSize: type.micro, color: colors.textMuted },
    people: { fontSize: type.caption, color: colors.textSecondary, marginTop: 2 },
    comment: {
      fontSize: type.body,
      color: colors.text,
      backgroundColor: colors.field,
      borderRadius: radius.field,
      padding: spacing.sm,
      marginTop: spacing.md,
    },
    line: { marginTop: spacing.sm, paddingVertical: spacing.xs },
    marked: {
      backgroundColor: colors.field,
      borderRadius: radius.field,
      padding: spacing.sm,
      borderStartWidth: 3,
      borderStartColor: colors.danger,
    },
    lineHead: { fontSize: type.micro, color: colors.textMuted },
    text: { fontSize: type.body, color: colors.text, marginTop: 2 },
    translated: { fontSize: type.body, color: colors.textSecondary, marginTop: 2 },
    status: { fontSize: type.caption, color: colors.textSecondary, marginTop: spacing.md },
    secondary: {
      marginTop: spacing.sm,
      paddingVertical: layout.cardRow,
      borderRadius: radius.field,
      backgroundColor: colors.field,
      alignItems: "center",
    },
    secondaryText: { fontSize: type.body, fontFamily: font.bold, color: colors.text },
    dangerText: { fontSize: type.body, fontFamily: font.bold, color: colors.danger },
    danger: {
      marginTop: spacing.sm,
      paddingVertical: layout.cardRow,
      borderRadius: radius.field,
      backgroundColor: colors.danger,
      alignItems: "center",
    },
    dangerButtonText: { fontSize: type.body, fontFamily: font.bold, color: colors.onAccent },
    busy: { opacity: 0.5 },
  });
