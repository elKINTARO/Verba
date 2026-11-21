import Ionicons from "@expo/vector-icons/Ionicons";
import { Tabs } from "expo-router/js-tabs";
import { StyleSheet, useWindowDimensions, View } from "react-native";

import { useTheme } from "@/hooks/useTheme";
import { useT } from "@/i18n/useT";

const WIDE_BREAKPOINT = 840;
const RAIL_WIDTH = 96;
const CONTENT_MAX_WIDTH = 760;

export default function AppLayout() {
  const t = useT();
  const { colors } = useTheme();
  // From a tablet's width up the bar moves to the side, as a rail. A phone-wide
  // bar stretched across a desktop browser leaves the icons far apart.
  const { width } = useWindowDimensions();
  const wide = width >= WIDE_BREAKPOINT;
  return (
    <View style={[styles.page, { backgroundColor: colors.screen }]}>
    <Tabs
      screenOptions={{
        tabBarPosition: wide ? "left" : "bottom",
        tabBarVariant: wide ? "material" : "uikit",
        tabBarLabelPosition: wide ? "below-icon" : undefined,
        sceneStyle: wide ? styles.column : undefined,
        tabBarActiveTintColor: colors.accent,
        tabBarInactiveTintColor: colors.textMuted,
        tabBarActiveBackgroundColor: colors.accentSoft,
        tabBarItemStyle: {
          borderRadius: 16,
          marginHorizontal: 8,
          marginVertical: 4,
          outlineWidth: 0,
        },
        tabBarStyle: wide
          ? { backgroundColor: colors.surface, borderColor: colors.border, width: RAIL_WIDTH }
          : { backgroundColor: colors.surface, borderTopColor: colors.border },
        headerShown: false,
      }}
    >
      <Tabs.Screen
        name="index"
        options={{
          title: t("chats_title"),
          tabBarIcon: ({ color, size, focused }) => (
            <Ionicons
              name={focused ? "chatbubbles" : "chatbubbles-outline"}
              color={color}
              size={size}
            />
          ),
        }}
      />
      <Tabs.Screen
        name="contacts"
        options={{
          title: t("contacts_title"),
          tabBarIcon: ({ color, size, focused }) => (
            <Ionicons name={focused ? "people" : "people-outline"} color={color} size={size} />
          ),
        }}
      />
      <Tabs.Screen
        name="settings"
        options={{
          title: t("settings_title"),
          tabBarIcon: ({ color, size, focused }) => (
            <Ionicons name={focused ? "settings" : "settings-outline"} color={color} size={size} />
          ),
        }}
      />
    </Tabs>
    </View>
  );
}

const styles = StyleSheet.create({
  page: { flex: 1 },
  // On a wide screen the chat list is a column, not a field of rows that run to
  // the far edge of a browser window.
  column: { width: "100%", maxWidth: CONTENT_MAX_WIDTH, marginHorizontal: "auto" },
});
