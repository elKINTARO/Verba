import { Redirect } from "expo-router";
import { ActivityIndicator, ScrollView, StyleSheet, Text, View } from "react-native";

import { ScreenTitle } from "@/components/ScreenTitle";
import { layout, radius, spacing, type, type ThemeColors, font } from "@/constants/theme";
import { useAdminUsage } from "@/hooks/useAdmin";
import { useSession } from "@/hooks/useAuth";
import { useThemedStyles } from "@/hooks/useTheme";
import { useT } from "@/i18n/useT";
import { apiErrorText } from "@/services/api";
import type { AdminUsage, UsageDay } from "@/types/admin";

const CHART_HEIGHT = 96;

export function barPercent(value: number, max: number): number {
  if (value <= 0 || max <= 0) return 0;
  return Math.max(2, Math.round((value / max) * 100));
}

export function formatUsd(value: number): string {
  if (value > 0 && value < 0.005) return "<$0.01";
  return `$${value.toFixed(2)}`;
}

export function formatCount(value: number): string {
  return String(value).replace(/\B(?=(\d{3})+(?!\d))/g, " ");
}

export function isFreeDay(day: UsageDay): boolean {
  return day.cost_usd === 0 && day.translations > 0;
}

export function cachePercent(cached: number, translations: number): number {
  return translations > 0 ? Math.round((cached / translations) * 100) : 0;
}

export function shortDay(iso: string): string {
  const [, month, day] = iso.split("-");
  return `${day}.${month}`;
}

export default function AdminUsageScreen() {
  const t = useT();
  const styles = useThemedStyles(makeStyles);
  const { data: me } = useSession();
  const usage = useAdminUsage();

  if (me && !me.is_admin) return <Redirect href="/(app)/settings" />;

  const error = apiErrorText(usage.error, t, "error_action_failed");

  return (
    <View style={styles.screen}>
      <ScreenTitle title={t("admin_usage")} back />
      <ScrollView contentContainerStyle={styles.container}>
        {error ? (
          <Text testID="usage-error" style={styles.error}>
            {error}
          </Text>
        ) : null}

        {usage.isLoading ? (
          <ActivityIndicator style={styles.loader} />
        ) : usage.data ? (
          <Body data={usage.data} styles={styles} t={t} />
        ) : null}
      </ScrollView>
    </View>
  );
}

type Styles = ReturnType<typeof makeStyles>;

function Body({
  data,
  styles,
  t,
}: {
  data: AdminUsage;
  styles: Styles;
  t: ReturnType<typeof useT>;
}) {
  const busiest = Math.max(...data.daily.map((day) => day.cost_usd), 0);

  return (
    <>
      <View style={styles.card}>
        <Text testID="usage-total" style={styles.total}>
          {formatUsd(data.cost_usd)}
        </Text>
        <Text style={styles.totalCaption}>{t("usage_estimate")}</Text>
      </View>

      <View style={styles.card}>
        <Line label={t("usage_translations")} value={formatCount(data.translations)} styles={styles} />
        {data.documents > 0 ? (
          <Line
            label={t("usage_documents")}
            value={formatCount(data.documents)}
            styles={styles}
          />
        ) : null}
        <Line
          label={t("usage_tokens")}
          value={`${formatCount(data.input_tokens)} / ${formatCount(data.output_tokens)}`}
          styles={styles}
        />
        <Line
          label={t("usage_cache_share")}
          value={`${cachePercent(data.cached, data.translations)}%`}
          styles={styles}
        />
        <Line label={t("usage_saved")} value={formatUsd(data.saved_usd)} styles={styles} />
        {data.unpriced_translations > 0 ? (
          <Line
            label={t("usage_unpriced")}
            value={formatCount(data.unpriced_translations)}
            styles={styles}
          />
        ) : null}
      </View>

      <Text style={styles.section}>{t("usage_by_day").toUpperCase()}</Text>
      <View style={styles.card}>
        <View testID="usage-chart" style={styles.chart}>
          {data.daily.map((day) => (
            <Bar key={day.day} day={day} max={busiest} styles={styles} />
          ))}
        </View>
        <View style={styles.axis}>
          <Text style={styles.axisText}>{shortDay(data.since)}</Text>
          <Text style={styles.axisText}>
            {shortDay(data.daily[data.daily.length - 1]?.day ?? data.since)}
          </Text>
        </View>
      </View>

      <Text style={styles.section}>{t("usage_models").toUpperCase()}</Text>
      <View style={styles.card}>
        {data.models.map((model) => (
          <Line
            key={model.model}
            label={model.model}
            value={
              model.cost_usd === null
                ? t("usage_unpriced")
                : `${formatCount(model.translations)} · ${formatUsd(model.cost_usd)}`
            }
            styles={styles}
          />
        ))}
      </View>

      <Text style={styles.disclaimer}>{t("usage_disclaimer")}</Text>
    </>
  );
}

function Line({ label, value, styles }: { label: string; value: string; styles: Styles }) {
  return (
    <View style={styles.line}>
      <Text style={styles.lineLabel} numberOfLines={1}>
        {label}
      </Text>
      <Text style={styles.lineValue}>{value}</Text>
    </View>
  );
}

function Bar({ day, max, styles }: { day: UsageDay; max: number; styles: Styles }) {
  const free = isFreeDay(day);
  return (
    <View
      testID="usage-bar"
      accessible
      accessibilityLabel={`${day.day} · ${formatCount(day.translations)} · ${formatUsd(day.cost_usd)}`}
      style={styles.barSlot}
    >
      <View
        style={[
          styles.bar,
          free && styles.barFree,
          { height: `${barPercent(day.cost_usd, max)}%` },
        ]}
      />
    </View>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    screen: { flex: 1, backgroundColor: colors.screen },
    container: { paddingHorizontal: layout.gutter, paddingBottom: layout.gutter },
    loader: { marginTop: spacing.xl },
    error: { color: colors.danger, fontSize: type.caption, marginBottom: spacing.md },

    card: {
      backgroundColor: colors.surface,
      borderRadius: radius.card,
      borderWidth: StyleSheet.hairlineWidth,
      borderColor: colors.hairline,
      paddingHorizontal: spacing.md,
      paddingVertical: spacing.xs,
      marginBottom: spacing.md,
    },
    total: {
      fontSize: type.screen,
      fontFamily: font.extraBold,
      color: colors.text,
      marginTop: spacing.sm,
    },
    totalCaption: {
      fontSize: type.caption,
      color: colors.textSecondary,
      marginBottom: spacing.sm,
    },
    section: {
      fontSize: type.caption,
      color: colors.textSecondary,
      letterSpacing: 0.6,
      marginBottom: spacing.xs,
      marginStart: spacing.xs,
    },

    line: {
      flexDirection: "row",
      alignItems: "center",
      gap: spacing.sm,
      paddingVertical: layout.cardRow,
    },
    lineLabel: { flex: 1, minWidth: 0, fontSize: type.body, color: colors.text },
    lineValue: { fontSize: type.caption, color: colors.textSecondary },

    chart: {
      flexDirection: "row",
      alignItems: "flex-end",
      gap: 2,
      height: CHART_HEIGHT,
      marginTop: spacing.md,
    },
    barSlot: { flex: 1, height: "100%", justifyContent: "flex-end" },
    bar: {
      minHeight: 2,
      borderTopLeftRadius: spacing.xs,
      borderTopRightRadius: spacing.xs,
      backgroundColor: colors.lensSky,
    },
    barFree: { minHeight: 4, backgroundColor: colors.border },
    axis: {
      flexDirection: "row",
      justifyContent: "space-between",
      marginTop: spacing.xs,
      marginBottom: spacing.sm,
    },
    axisText: { fontSize: type.micro, color: colors.textMuted },

    disclaimer: { fontSize: type.caption, color: colors.textMuted, marginTop: spacing.xs },
  });
