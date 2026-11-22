import { LinearGradient } from "expo-linear-gradient";
import { Redirect } from "expo-router";
import { useState } from "react";
import { ActivityIndicator, ScrollView, StyleSheet, Text, View } from "react-native";

import { OnboardingBackdrop } from "@/components/OnboardingBackdrop";
import { ScreenTitle } from "@/components/ScreenTitle";
import { Segmented } from "@/components/Segmented";
import { font, layout, radius, spacing, type, type ThemeColors } from "@/constants/theme";
import { USAGE_PERIODS, useAdminUsage, type UsagePeriod } from "@/hooks/useAdmin";
import { useSession } from "@/hooks/useAuth";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";
import { useT, useUiLang } from "@/i18n/useT";
import { apiErrorText } from "@/services/api";
import type { AdminUsage, UsageDay } from "@/types/admin";

const CHART_HEIGHT = 130;
const TILE_NUMBER_LINE = 36;
const WEEK = 7;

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

export function cachePercent(cached: number, translations: number): number {
  return translations > 0 ? Math.round((cached / translations) * 100) : 0;
}

export function shortDay(iso: string): string {
  const [, month, day] = iso.split("-");
  return `${day}.${month}`;
}

// A week reads best by day names; a month or a quarter by its first and last date.
export function weekday(iso: string, lang: string): string {
  const name = new Date(`${iso}T12:00:00Z`).toLocaleDateString(lang, {
    weekday: "short",
    timeZone: "UTC",
  });
  return name.charAt(0).toLocaleUpperCase() + name.slice(1).replace(/\.$/, "");
}

const PERIOD_LABEL = { 7: "usage_days_7", 30: "usage_days_30", 90: "usage_days_90" } as const;

export default function AdminUsageScreen() {
  const t = useT();
  const styles = useThemedStyles(makeStyles);
  const { data: me } = useSession();
  const [days, setDays] = useState<UsagePeriod>(WEEK);
  const usage = useAdminUsage(days);

  if (me && !me.is_admin) return <Redirect href="/(app)/settings" />;

  const error = apiErrorText(usage.error, t, "error_action_failed");

  return (
    <View style={styles.screen}>
      <OnboardingBackdrop />
      <ScreenTitle title={t("admin_usage")} back />
      <ScrollView contentContainerStyle={styles.container}>
        <Segmented
          testIDPrefix="usage-period"
          label={t("usage_period")}
          value={String(days)}
          onChange={(key) => setDays(Number(key) as UsagePeriod)}
          options={USAGE_PERIODS.map((period) => ({
            key: String(period),
            label: t(PERIOD_LABEL[period]),
          }))}
        />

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
  const { colors } = useTheme();
  const uiLang = useUiLang();
  const busiest = Math.max(...data.daily.map((day) => day.translations), 0);
  const week = data.daily.length <= WEEK;
  const last = data.daily[data.daily.length - 1];

  return (
    <>
      <View style={styles.tiles}>
        <View style={[styles.tile, styles.tileHero]}>
          <LinearGradient
            colors={[colors.accentFrom, colors.accent]}
            start={{ x: 0, y: 0 }}
            end={{ x: 0.6, y: 1 }}
            style={styles.fill}
          />
          <Text style={[styles.tileLabel, styles.tileLabelHero]}>{t("usage_translations")}</Text>
          <Text testID="usage-translations" style={[styles.tileNumber, styles.tileNumberHero]}>
            {formatCount(data.translations)}
          </Text>
        </View>
        <Tile label={t("usage_estimate")} value={formatUsd(data.cost_usd)} testID="usage-total" styles={styles} />
        <Tile
          label={t("usage_cache_share")}
          value={`${cachePercent(data.cached, data.translations)}%`}
          styles={styles}
        />
        <Tile label={t("usage_documents")} value={formatCount(data.documents)} styles={styles} />
      </View>

      <View style={styles.card}>
        <Text style={styles.cardTitle}>{t("usage_by_day")}</Text>
        <View testID="usage-chart" style={[styles.chart, { gap: barGap(data.daily.length) }]}>
          {data.daily.map((day) => (
            <Bar
              key={day.day}
              day={day}
              max={busiest}
              latest={day === last}
              round={week}
              styles={styles}
            />
          ))}
        </View>
        {week ? (
          <View style={[styles.axis, { gap: barGap(data.daily.length) }]}>
            {data.daily.map((day) => (
              <Text key={day.day} style={styles.axisDay}>
                {weekday(day.day, uiLang)}
              </Text>
            ))}
          </View>
        ) : (
          <View style={styles.axis}>
            <Text style={styles.axisText}>{shortDay(data.since)}</Text>
            <View style={styles.spacer} />
            <Text style={styles.axisText}>{shortDay(last?.day ?? data.since)}</Text>
          </View>
        )}
      </View>

      <View style={styles.card}>
        <Text style={styles.cardTitle}>{t("usage_details")}</Text>
        <Line
          label={t("usage_tokens")}
          value={`${formatCount(data.input_tokens)} / ${formatCount(data.output_tokens)}`}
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

      {data.models.length > 0 ? (
        <View style={styles.card}>
          <Text style={styles.cardTitle}>{t("usage_models")}</Text>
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
      ) : null}

      <Text style={styles.disclaimer}>{t("usage_disclaimer")}</Text>
    </>
  );
}

function barGap(count: number): number {
  if (count <= WEEK) return spacing.sm + 2;
  return count <= 31 ? 3 : 1;
}

function Tile({
  label,
  value,
  testID,
  styles,
}: {
  label: string;
  value: string;
  testID?: string;
  styles: Styles;
}) {
  return (
    <View style={styles.tile}>
      <Text style={styles.tileLabel} numberOfLines={1}>
        {label}
      </Text>
      <Text testID={testID} style={styles.tileNumber} numberOfLines={1} adjustsFontSizeToFit>
        {value}
      </Text>
    </View>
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

function Bar({
  day,
  max,
  latest,
  round,
  styles,
}: {
  day: UsageDay;
  max: number;
  latest: boolean;
  round: boolean;
  styles: Styles;
}) {
  const { colors } = useTheme();
  const height = barPercent(day.translations, max);
  return (
    <View
      testID="usage-bar"
      accessible
      accessibilityLabel={`${day.day} · ${formatCount(day.translations)} · ${formatUsd(day.cost_usd)}`}
      style={styles.barSlot}
    >
      {height > 0 ? (
        <LinearGradient
          colors={latest ? [colors.accentFrom, colors.accent] : [colors.lensSky, colors.lensSand]}
          style={[styles.bar, round ? styles.barRound : styles.barThin, { height: `${height}%` }]}
        />
      ) : (
        <View style={styles.barEmpty} />
      )}
    </View>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    screen: { flex: 1, backgroundColor: colors.screen },
    container: {
      width: "100%",
      maxWidth: 640,
      alignSelf: "center",
      paddingHorizontal: spacing.md,
      paddingTop: spacing.sm,
      paddingBottom: layout.gutter,
      gap: spacing.sm + spacing.xs,
    },
    loader: { marginTop: spacing.xl },
    error: { color: colors.danger, fontSize: type.caption },
    fill: { ...StyleSheet.absoluteFill, zIndex: -1 },

    tiles: {
      flexDirection: "row",
      flexWrap: "wrap",
      gap: spacing.sm + 2,
      marginTop: spacing.xs,
    },
    tile: {
      flexGrow: 1,
      flexBasis: "45%",
      padding: spacing.md,
      borderRadius: radius.option,
      backgroundColor: colors.surface,
      borderWidth: StyleSheet.hairlineWidth,
      borderColor: colors.hairline,
      overflow: "hidden",
      zIndex: 0,
    },
    tileHero: { borderWidth: 0 },
    tileLabel: { fontSize: type.caption, fontFamily: font.bold, color: colors.textSecondary },
    tileLabelHero: { color: colors.onAccent, opacity: 0.8 },
    tileNumber: {
      fontSize: type.display,
      lineHeight: TILE_NUMBER_LINE,
      fontFamily: font.extraBold,
      letterSpacing: -1,
      color: colors.text,
      marginTop: spacing.xs,
    },
    tileNumberHero: { color: colors.onAccent },

    card: {
      backgroundColor: colors.surface,
      borderRadius: radius.option,
      borderWidth: StyleSheet.hairlineWidth,
      borderColor: colors.hairline,
      padding: spacing.md + 2,
    },
    cardTitle: { fontSize: type.small, fontFamily: font.extraBold, color: colors.text },

    line: {
      flexDirection: "row",
      alignItems: "center",
      gap: spacing.sm,
      paddingTop: layout.cardRow,
    },
    lineLabel: { flex: 1, minWidth: 0, fontSize: type.body, fontFamily: font.regular, color: colors.text },
    lineValue: { fontSize: type.caption, fontFamily: font.bold, color: colors.textSecondary },

    chart: {
      flexDirection: "row",
      alignItems: "flex-end",
      height: CHART_HEIGHT,
      marginTop: spacing.md + 2,
    },
    barSlot: { flex: 1, height: "100%", justifyContent: "flex-end" },
    bar: { width: "100%" },
    barRound: {
      borderTopStartRadius: radius.tile - 2,
      borderTopEndRadius: radius.tile - 2,
      borderBottomStartRadius: spacing.xs,
      borderBottomEndRadius: spacing.xs,
    },
    barThin: { borderTopStartRadius: 2, borderTopEndRadius: 2 },
    barEmpty: { height: 2, borderRadius: 1, backgroundColor: colors.border },
    axis: { flexDirection: "row", marginTop: spacing.sm },
    axisDay: {
      flex: 1,
      textAlign: "center",
      fontSize: type.micro,
      fontFamily: font.bold,
      color: colors.textMuted,
    },
    axisText: { fontSize: type.micro, fontFamily: font.bold, color: colors.textMuted },
    spacer: { flex: 1 },

    disclaimer: {
      fontSize: type.caption,
      fontFamily: font.regular,
      color: colors.textMuted,
      marginHorizontal: spacing.sm,
    },
  });
