type NotificationsModule = typeof import("expo-notifications");

let cached: NotificationsModule | null | undefined;

export function loadNotifications(): NotificationsModule | null {
  if (cached !== undefined) return cached;
  try {
    cached = require("expo-notifications") as NotificationsModule;
  } catch {
    cached = null;
  }
  return cached;
}
