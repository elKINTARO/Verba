import { useFocusEffect, useRouter } from "expo-router";
import { useCallback, useMemo, useState } from "react";
import { ActivityIndicator, FlatList, Pressable, SectionList, StyleSheet, Text, View } from "react-native";

import { ActionSheet } from "@/components/ActionSheet";
import { PersonRow } from "@/components/PersonRow";
import { ScreenTitle } from "@/components/ScreenTitle";
import { SearchField } from "@/components/SearchField";
import { PhoneField } from "@/components/PhoneField";
import { DEFAULT_COUNTRY, toE164, type Country } from "@/constants/countries";
import { Icon } from "@/components/Icon";
import { InviteCard } from "@/components/InviteCard";
import { control, layout, spacing, type, type ThemeColors, font } from "@/constants/theme";
import { useSession } from "@/hooks/useAuth";
import { useChats, useDeleteChat, useOpenDirectChat } from "@/hooks/useChats";
import {
  canLookUp,
  useAddContact,
  useContacts,
  useFindByPhone,
  useRemoveContact,
} from "@/hooks/useContacts";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";
import { useT, useUiLang } from "@/i18n/useT";
import { RTL_LAYOUT } from "@/services/layoutDirection";
import { personName, type ContactPerson } from "@/types/contact";

const NO_LETTER = "#";

function sectionsOf(people: ContactPerson[], lang: string) {
  const groups = new Map<string, ContactPerson[]>();
  for (const person of people) {
    const first = Array.from(personName(person).trim())[0] ?? "";
    const letter = /^\p{L}$/u.test(first) ? first.toLocaleUpperCase(lang) : NO_LETTER;
    groups.set(letter, [...(groups.get(letter) ?? []), person]);
  }
  return [...groups.entries()]
    .sort(([a], [b]) => (a === NO_LETTER ? 1 : b === NO_LETTER ? -1 : a.localeCompare(b, lang)))
    .map(([title, data]) => ({ title, data }));
}

export default function ContactsScreen() {
  const [country, setCountry] = useState<Country>(DEFAULT_COUNTRY);
  const [digits, setDigits] = useState("");
  const [adding, setAdding] = useState(false);
  const [query, setQuery] = useState("");
  const [justAdded, setJustAdded] = useState<string | null>(null);
  const [removeTarget, setRemoveTarget] = useState<ContactPerson | null>(null);

  const router = useRouter();
  const t = useT();
  const uiLang = useUiLang();
  const { data: reader } = useSession();
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);

  const contacts = useContacts();
  useFocusEffect(
    useCallback(() => {
      return () => {
        setDigits("");
        setQuery("");
        setAdding(false);
        setJustAdded(null);
      };
    }, []),
  );

  const searching = adding && canLookUp(digits, country);
  const sections = useMemo(() => {
    const needle = query.trim().toLocaleLowerCase(uiLang);
    const shown = (contacts.data ?? []).filter(
      (person) =>
        !needle ||
        personName(person).toLocaleLowerCase(uiLang).includes(needle) ||
        (person.phone ?? "").includes(needle),
    );
    return sectionsOf(shown, uiLang);
  }, [contacts.data, query, uiLang]);
  const total = (contacts.data ?? []).length;
  const lookup = useFindByPhone(toE164(digits, country), searching);
  const addContact = useAddContact();
  const removeContact = useRemoveContact();
  const openChat = useOpenDirectChat();
  const { data: chats } = useChats();
  const deleteChat = useDeleteChat();

  const message = useCallback(
    (person: ContactPerson) =>
      openChat.mutate(person.id, { onSuccess: (chat) => router.push(`/chat/${chat.id}`) }),
    [openChat, router],
  );

  const add = useCallback(
    (person: ContactPerson) => {
      setJustAdded(person.id);
      addContact.mutate(person);
    },
    [addContact],
  );

  const confirmRemoval = useCallback(
    (keepChat: boolean) => {
      const person = removeTarget;
      setRemoveTarget(null);
      if (!person) return;
      setJustAdded(null);
      removeContact.mutate(person.id);
      if (keepChat) return;
      const chat = chats?.find(
        (c) => c.type === "direct" && c.participants.some((p) => p.id === person.id),
      );
      if (chat) deleteChat.mutate({ chatId: chat.id, scope: "me" });
    },
    [removeTarget, removeContact, chats, deleteChat],
  );

  const rowFor = (person: ContactPerson) => (
    <PersonRow
      person={person}
      readerLanguage={reader?.reading_language}
      justAdded={justAdded === person.id && person.is_contact}
      onOpen={() => router.push(`/contact/${person.id}`)}
      onMessage={() => message(person)}
      onAdd={() => add(person)}
      onRemove={() => setRemoveTarget(person)}
    />
  );

  return (
    <View style={styles.container}>
      <ScreenTitle title={t("contacts_title")} />

      <View style={styles.searchWrap}>
        <View style={styles.searchRow}>
          <View style={[styles.searchField, adding && styles.phoneField]}>
            {adding ? (
              <PhoneField
                testID="contact-phone"
                country={country}
                digits={digits}
                onChange={(nextCountry, entered) => {
                  setCountry(nextCountry);
                  setDigits(entered.slice(0, 15));
                  setJustAdded(null);
                }}
              />
            ) : (
              <SearchField
                testID="contact-search"
                value={query}
                onChangeText={setQuery}
                placeholder={t("search_contacts_placeholder")}
              />
            )}
          </View>
          <Pressable
            testID="contact-lookup-toggle"
            onPress={() => {
              setAdding((on) => !on);
              setDigits("");
              setJustAdded(null);
            }}
            accessibilityRole="button"
            accessibilityState={{ expanded: adding }}
            accessibilityLabel={t(adding ? "action_cancel" : "action_add_contact")}
            style={styles.plus}
          >
            {adding ? (
              <Icon name="close" size={24} color={colors.accent} />
            ) : (
              <Icon name="plus" size={24} color={colors.accent} />
            )}
          </Pressable>
        </View>
        {adding ? <Text style={styles.hint}>{t("contacts_lookup_hint")}</Text> : null}
      </View>

      {searching ? (
        <FlatList
          testID="contacts-list"
          data={lookup.data ?? []}
          keyExtractor={(person) => person.id}
          keyboardShouldPersistTaps="handled"
          keyboardDismissMode="on-drag"
          renderItem={({ item }) => rowFor(item)}
          ListEmptyComponent={
            lookup.isFetching ? (
              <ActivityIndicator style={styles.loader} />
            ) : (
              <Text style={styles.empty}>
                {lookup.isError
                  ? t("contacts_lookup_failed")
                  : t("contacts_nobody_with_that_number")}
              </Text>
            )
          }
        />
      ) : contacts.isLoading ? (
        <ActivityIndicator style={styles.loader} />
      ) : (
        <SectionList
          testID="contacts-list"
          sections={sections}
          keyExtractor={(person) => person.id}
          keyboardShouldPersistTaps="handled"
          keyboardDismissMode="on-drag"
          stickySectionHeadersEnabled={false}
          renderItem={({ item }) => rowFor(item)}
          renderSectionHeader={({ section }) => (
            <Text style={styles.letter}>{section.title}</Text>
          )}
          ListHeaderComponent={
            <>
              {query ? null : <InviteCard />}
              {total > 0 ? (
                <Text testID="contacts-count" style={styles.count}>
                  {t("contacts_count").replace("{n}", String(total))}
                </Text>
              ) : null}
            </>
          }
          ListEmptyComponent={
            <View style={styles.emptyBox}>
              <Icon name="users" size={44} color={colors.textMuted} />
              {total > 0 ? (
                <Text testID="contacts-no-match" style={styles.emptyTitle}>
                  {t("search_nothing_found")}
                </Text>
              ) : (
                <>
                  <Text style={styles.emptyTitle}>{t("contacts_empty_title")}</Text>
                  <Text style={styles.empty}>
                    {contacts.isError ? t("error_load_contacts") : t("contacts_empty_hint")}
                  </Text>
                </>
              )}
            </View>
          }
        />
      )}

      <ActionSheet
        visible={removeTarget !== null}
        title={t("remove_contact_title")}
        onClose={() => setRemoveTarget(null)}
        actions={[
          {
            key: "keep-chat",
            label: t("remove_contact_keep_chat"),
            onPress: () => confirmRemoval(true),
          },
          {
            key: "with-chat",
            label: t("remove_contact_with_chat"),
            destructive: true,
            onPress: () => confirmRemoval(false),
          },
        ]}
      />
    </View>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    container: { flex: 1, backgroundColor: colors.screen },
    searchWrap: { paddingBottom: spacing.sm },
    searchRow: { flexDirection: "row", alignItems: "center", paddingEnd: layout.gutter },
    searchField: { flex: 1 },
    phoneField: { paddingStart: layout.gutter, paddingEnd: spacing.sm },
    plus: {
      width: control.newChat,
      height: control.newChat,
      borderRadius: control.newChat / 2,
      backgroundColor: colors.chip,
      alignItems: "center",
      justifyContent: "center",
    },
    letter: {
      fontSize: type.micro,
      fontFamily: font.extraBold,
      color: colors.textMuted,
      paddingHorizontal: layout.gutter,
      paddingTop: spacing.md,
      paddingBottom: spacing.xs,
    },
    count: {
      fontSize: type.micro,
      fontFamily: font.extraBold,
      color: colors.textMuted,
      letterSpacing: 1.1,
      textTransform: RTL_LAYOUT ? "none" : "uppercase",
      paddingHorizontal: layout.gutter,
      paddingTop: spacing.xs,
    },
    hint: { fontSize: type.caption, color: colors.textMuted, marginTop: spacing.sm, paddingHorizontal: layout.gutter },
    loader: { marginTop: spacing.lg },
    emptyBox: {
      alignItems: "center",
      marginTop: spacing.xxl,
      paddingHorizontal: spacing.xl,
      gap: spacing.sm,
    },
    emptyTitle: { fontSize: type.body, fontFamily: font.bold, color: colors.text },
    empty: { textAlign: "center", color: colors.textMuted, marginTop: spacing.lg },
  });
