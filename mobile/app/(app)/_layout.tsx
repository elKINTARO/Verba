import Ionicons from "@expo/vector-icons/Ionicons";
import { Tabs } from "expo-router/js-tabs";
import { StyleSheet, useWindowDimensions, View } from "react-native";

import { breakpoints } from "@/constants/theme";
import { useTheme } from "@/hooks/useTheme";
import { useT } from "@/i18n/useT";

const RAIL_WIDTH = 120;
const CONTENT_MAX_WIDTH = 760;

export default function AppLayout() {
  const t = useT();
  const { colors } = useTheme();
  // From a tablet's width up the bar moves to the side, as a rail. A phone-wide
  // bar stretched across a desktop browser leaves the icons far apart.
  const { width } = useWindowDimensions();
  const wide = width >= breakpoints.wide;
  // Inactive tabs stay mounted underneath on the web, so every scene keeps the
  // full width and an opaque background; the column is made with padding, or
  // the screen below would show through on both sides.
  const sidePad = wide ? Math.max(0, (width - RAIL_WIDTH - CONTENT_MAX_WIDTH) / 2) : 0;
  const scene = { backgroundColor: colors.screen, paddingHorizontal: sidePad };
  return (
    <View style={[styles.page, { backgroundColor: colors.screen }]}>
    <Tabs
      screenOptions={{
        tabBarPosition: wide ? "left" : "bottom",
        tabBarVariant: wide ? "material" : "uikit",
        tabBarLabelPosition: wide ? "below-icon" : undefined,
        sceneStyle: wide ? scene : undefined,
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
          // The chat list fills the width: it carries the open conversation beside it.
          sceneStyle: wide ? { backgroundColor: colors.screen } : undefined,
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
});
