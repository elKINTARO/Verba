import { Redirect } from "expo-router";
import { useMemo, useState } from "react";
import { ActivityIndicator, FlatList, Pressable, StyleSheet, Text, View } from "react-native";

import { ActionSheet, type SheetAction } from "@/components/ActionSheet";
import { PhoneField } from "@/components/PhoneField";
import { PrimaryButton } from "@/components/PrimaryButton";
import { ScreenTitle } from "@/components/ScreenTitle";
import { SearchField } from "@/components/SearchField";
import { TextField } from "@/components/TextField";
import { DEFAULT_COUNTRY, toE164, type Country } from "@/constants/countries";
import { layout, radius, spacing, type, type ThemeColors } from "@/constants/theme";
import { useAdminPeople, useAllowPhone, useDisallowPhone, useSetAdmin } from "@/hooks/useAdmin";
import { useSession } from "@/hooks/useAuth";
import { useConfirm } from "@/hooks/useConfirm";
import { useThemedStyles } from "@/hooks/useTheme";
import type { TFunc, TKey } from "@/i18n/strings";
import { useT } from "@/i18n/useT";
import { apiErrorText } from "@/services/api";
import type { AdminPerson } from "@/types/admin";

const NOTE_MAX = 120;

export function personTitle(person: AdminPerson): string {
  return person.display_name?.trim() || person.phone || "—";
}

export function personHaystack(person: AdminPerson): string {
  return [person.display_name, person.phone, person.note].filter(Boolean).join(" ").toLowerCase();
}

export function personSubtitle(person: AdminPerson, t: TFunc): string {
  return [
    personTitle(person) === person.phone ? null : person.phone,
    person.note,
    person.has_account ? null : t("admin_never_signed_in"),
  ]
    .filter(Boolean)
    .join(" · ");
}

export function emptyMessage(query: string): TKey {
  return query.trim() ? "search_nothing_found" : "admin_empty";
}

type Attempt = { error: unknown; submittedAt: number };

export function lastRefusal(attempts: Attempt[]): unknown {
  const nothingYet: Attempt = { error: null, submittedAt: -1 };
  return attempts.reduce(
    (latest, attempt) => (attempt.submittedAt > latest.submittedAt ? attempt : latest),
    nothingYet,
  ).error;
}

export type RowAction = {
  key: "admin" | "revoke" | "restore";
  labelKey: TKey;
  destructive?: boolean;
};

export function rowActions(
  person: AdminPerson,
  me: { id?: string; phone?: string | null } | null | undefined,
): RowAction[] {
  if (!me?.id) return [];

  const actions: RowAction[] = [];
  const someoneElse = person.user_id && person.user_id !== me.id;
  if (someoneElse && person.has_access) {
    actions.push({
      key: "admin",
      labelKey: person.is_admin ? "admin_dismiss_admin" : "admin_make_admin",
    });
  } else if (someoneElse && person.is_admin) {
    actions.push({ key: "admin", labelKey: "admin_dismiss_admin" });
  }
  if (person.phone && person.phone !== me.phone) {
    actions.push(
      person.has_access
        ? { key: "revoke", labelKey: "admin_revoke_access", destructive: true }
        : { key: "restore", labelKey: "admin_restore_access" },
    );
  }
  return actions;
}

export default function AdminPeopleScreen() {
  const [country, setCountry] = useState<Country>(DEFAULT_COUNTRY);
  const [digits, setDigits] = useState("");
  const [note, setNote] = useState("");
  const [query, setQuery] = useState("");
  const [target, setTarget] = useState<AdminPerson | null>(null);

  const t = useT();
  const styles = useThemedStyles(makeStyles);
  const confirm = useConfirm();

  const { data: me } = useSession();
  const people = useAdminPeople();
  const allow = useAllowPhone();
  const disallow = useDisallowPhone();
  const setAdmin = useSetAdmin();

  const complete = digits.length >= country.digits;
  const busy = allow.isPending || disallow.isPending || setAdmin.isPending;

  const add = () => {
    allow.mutate(
      { phone: toE164(digits, country), note: note.trim() || null },
      {
        onSuccess: () => {
          setDigits("");
          setNote("");
        },
      },
    );
  };

  const error =
    apiErrorText(lastRefusal([allow, disallow, setAdmin]), t, "error_action_failed") ??
    apiErrorText(people.error, t, "error_action_failed");

  const shown = useMemo(() => {
    const needle = query.trim().toLowerCase();
    const rows = people.data ?? [];
    return needle ? rows.filter((person) => personHaystack(person).includes(needle)) : rows;
  }, [people.data, query]);

  const sheetFor = (person: AdminPerson): SheetAction[] =>
    rowActions(person, me).map((action) => ({
      key: action.key,
      label: t(action.labelKey),
      destructive: action.destructive,
      onPress: () => {
        setTarget(null);
        if (action.key === "admin") {
          setAdmin.mutate({ userId: person.user_id!, isAdmin: !person.is_admin });
          return;
        }
        if (action.key === "restore") {
          allow.mutate({ phone: person.phone!, note: person.note });
          return;
        }
        confirm(
          t("admin_revoke_confirm"),
          () => disallow.mutate(person.phone!),
          "admin_revoke_access",
        );
      },
    }));

  const renderRow = (person: AdminPerson) => {
    const subtitle = personSubtitle(person, t);
    return (
      <Pressable
        testID={`admin-row-${person.phone ?? person.user_id}`}
        accessibilityRole="button"
        onPress={() => setTarget(person)}
        disabled={busy}
        style={({ pressed }) => [styles.row, pressed && styles.rowPressed]}
      >
        <View style={styles.rowMiddle}>
          <Text style={styles.rowTitle} numberOfLines={1}>
            {personTitle(person)}
          </Text>
          {subtitle ? (
            <Text style={styles.rowSub} numberOfLines={1}>
              {subtitle}
            </Text>
          ) : null}
        </View>
        {person.is_admin ? <Text style={styles.badge}>{t("admin_badge")}</Text> : null}
        {person.has_access ? null : (
          <Text style={styles.badgeMuted}>{t("admin_no_access")}</Text>
        )}
      </Pressable>
    );
  };

  if (me && !me.manages_people) return <Redirect href="/(app)/settings" />;

  return (
    <View style={styles.screen}>
      <ScreenTitle
        title={t("admin_people")}
        back
        right={busy ? <ActivityIndicator testID="admin-busy" /> : undefined}
      />

      <View style={styles.addBox}>
        <PhoneField
          testID="admin-phone"
          country={country}
          digits={digits}
          onChange={(nextCountry, entered) => {
            setCountry(nextCountry);
            setDigits(entered.slice(0, 15));
          }}
        />
        <TextField
          testID="admin-note"
          label={t("admin_note_label")}
          value={note}
          onChangeText={setNote}
          maxLength={NOTE_MAX}
          style={styles.note}
        />
        <PrimaryButton
          title={t("admin_add_action")}
          onPress={add}
          disabled={!complete}
          loading={allow.isPending}
        />
        <Text style={styles.hint}>{t("admin_add_hint")}</Text>
      </View>

      {error ? (
        <Text testID="admin-error" style={styles.error}>
          {error}
        </Text>
      ) : null}

      <SearchField
        testID="admin-search"
        value={query}
        onChangeText={setQuery}
        placeholder={t("admin_search_placeholder")}
      />

      {people.isLoading ? (
        <ActivityIndicator style={styles.loader} />
      ) : (
        <FlatList
          data={shown}
          keyExtractor={(person) => person.phone ?? person.user_id ?? ""}
          keyboardShouldPersistTaps="handled"
          contentContainerStyle={styles.list}
          renderItem={({ item }) => renderRow(item)}
          ListEmptyComponent={<Text style={styles.empty}>{t(emptyMessage(query))}</Text>}
        />
      )}

      <ActionSheet
        visible={target !== null && rowActions(target, me).length > 0}
        title={target ? personTitle(target) : undefined}
        onClose={() => setTarget(null)}
        actions={target ? sheetFor(target) : []}
      />
    </View>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    screen: { flex: 1, backgroundColor: colors.screen },
    addBox: { paddingHorizontal: layout.gutter, gap: spacing.sm, marginBottom: spacing.md },
    note: { marginBottom: 0 },
    hint: { fontSize: type.caption, color: colors.textMuted },
    error: {
      color: colors.danger,
      fontSize: type.caption,
      paddingHorizontal: layout.gutter,
      marginBottom: spacing.sm,
    },
    list: { paddingTop: spacing.sm },
    row: {
      flexDirection: "row",
      alignItems: "center",
      gap: spacing.sm,
      paddingVertical: layout.cardRow,
      paddingHorizontal: layout.gutter,
    },
    rowPressed: { backgroundColor: colors.field },
    rowMiddle: { flex: 1, minWidth: 0 },
    rowTitle: { fontSize: type.body, color: colors.text },
    rowSub: { fontSize: type.caption, color: colors.textMuted, marginTop: 2 },
    badge: {
      fontSize: type.caption,
      color: colors.onAccent,
      backgroundColor: colors.accent,
      borderRadius: radius.pill,
      paddingHorizontal: spacing.sm,
      paddingVertical: 2,
      overflow: "hidden",
    },
    badgeMuted: {
      fontSize: type.caption,
      color: colors.textSecondary,
      borderColor: colors.border,
      borderWidth: 1,
      borderRadius: radius.pill,
      paddingHorizontal: spacing.sm,
      paddingVertical: 2,
      overflow: "hidden",
    },
    loader: { marginTop: spacing.lg },
    empty: { textAlign: "center", color: colors.textMuted, marginTop: spacing.xl },
  });
