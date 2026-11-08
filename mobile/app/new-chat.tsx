import MaterialCommunityIcons from "@expo/vector-icons/MaterialCommunityIcons";
import { Stack, useRouter } from "expo-router";
import { useMemo, useState } from "react";
import { ActivityIndicator, FlatList, Pressable, StyleSheet, Text, View } from "react-native";

import { Avatar } from "@/components/Avatar";
import { ScreenTitle } from "@/components/ScreenTitle";
import { SettingsGroup } from "@/components/SettingsGroup";
import { SettingsRow } from "@/components/SettingsRow";
import { SearchField } from "@/components/SearchField";
import { avatar, layout, spacing, type, type ThemeColors, font } from "@/constants/theme";
import { useOpenDirectChat } from "@/hooks/useChats";
import { useContacts } from "@/hooks/useContacts";
import { useTheme, useThemedStyles } from "@/hooks/useTheme";
import { useT } from "@/i18n/useT";
import { personName, type ContactPerson } from "@/types/contact";

export function matchContacts(people: ContactPerson[], query: string): ContactPerson[] {
  const term = query.trim().toLocaleLowerCase();
  if (!term) return people;
  return people.filter((person) =>
    [personName(person), person.display_name].some((name) =>
      name.toLocaleLowerCase().includes(term),
    ),
  );
}

export default function NewChatScreen() {
  const [query, setQuery] = useState("");

  const router = useRouter();
  const t = useT();
  const { colors } = useTheme();
  const styles = useThemedStyles(makeStyles);

  const contacts = useContacts();
  const openChat = useOpenDirectChat();

  const people = useMemo(() => matchContacts(contacts.data ?? [], query), [contacts.data, query]);

  const message = (person: ContactPerson) =>
    openChat.mutate(person.id, {
      onSuccess: (chat) => router.replace(`/chat/${chat.id}`),
    });

  return (
    <View style={styles.screen}>
      <Stack.Screen options={{ title: t("new_chat_title") }} />

      <ScreenTitle title={t("new_chat_title")} back />

      <SearchField
        testID="contact-search"
        value={query}
        onChangeText={setQuery}
        placeholder={t("new_chat_search_placeholder")}
      />

      <View style={styles.groupWrap}>
        <SettingsGroup>
          <SettingsRow
            testID="new-group-row"
            icon="users"
            label={t("group_new_title")}
            onPress={() => router.push("/group/new")}
          />
        </SettingsGroup>
      </View>

      {contacts.isLoading ? (
        <ActivityIndicator style={styles.loader} />
      ) : (
        <FlatList
          data={people}
          keyExtractor={(person) => person.id}
          keyboardShouldPersistTaps="handled"
          renderItem={({ item }) => {
            const name = personName(item);
            return (
              <Pressable
                testID="new-chat-person"
                onPress={() => message(item)}
                accessibilityRole="button"
                accessibilityLabel={name}
                style={({ pressed }) => [styles.personRow, pressed && styles.pressed]}
              >
                <Avatar name={name} size={avatar.row} />
                <Text style={styles.personName} numberOfLines={1}>
                  {name}
                </Text>
              </Pressable>
            );
          }}
          ListEmptyComponent={
            <Text style={styles.empty}>
              {contacts.isError
                ? t("error_load_contacts")
                : query.trim()
                  ? t("new_chat_nobody_found")
                  : t("contacts_empty_hint")}
            </Text>
          }
        />
      )}
    </View>
  );
}

const makeStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    screen: { flex: 1, backgroundColor: colors.screen },
    groupWrap: { paddingHorizontal: layout.gutter, paddingTop: spacing.sm, paddingBottom: spacing.sm },
    personRow: {
      flexDirection: "row",
      alignItems: "center",
      gap: spacing.sm,
      paddingHorizontal: layout.gutter,
      paddingVertical: layout.rowVertical,
    },
    personName: { flex: 1, minWidth: 0, fontSize: type.body, color: colors.text },
    pressed: { opacity: 0.6 },
    loader: { marginTop: spacing.lg },
    empty: {
      textAlign: "center",
      color: colors.textMuted,
      paddingHorizontal: spacing.md,
      marginTop: spacing.lg,
    },
  });
