import Constants from "expo-constants";
import { router } from "expo-router";
import { Platform } from "react-native";

import { apiFetch } from "@/services/api";
import { loadNotifications } from "@/services/pushModule";

let currentToken: string | null = null;

const openChats: string[] = [];

export function openChat(chatId: string): void {
  openChats.push(chatId);
  void dismissChatNotifications(chatId);
}

async function dismissChatNotifications(chatId: string): Promise<void> {
  if (Platform.OS === "web") return;
  const notifications = loadNotifications();
  if (!notifications) return;
  try {
    const shown = await notifications.getPresentedNotificationsAsync();
    await Promise.all(
      shown
        .filter((shownOne) => shownOne.request.content.data?.chat_id === chatId)
        .map((shownOne) => notifications.dismissNotificationAsync(shownOne.request.identifier)),
    );
  } catch {
  }
}

export function unreadTotal(chats: { unread_count: number }[]): number {
  return chats.reduce((sum, chat) => sum + chat.unread_count, 0);
}

export async function showUnreadOnIcon(count: number): Promise<void> {
  if (Platform.OS === "web") return;
  const notifications = loadNotifications();
  if (!notifications) return;
  try {
    await notifications.setBadgeCountAsync(count);
  } catch {
  }
}

export type NotificationPermission = { granted: boolean; canAskAgain: boolean };

export async function readNotificationPermission(): Promise<NotificationPermission | null> {
  if (Platform.OS === "web") return null;
  const notifications = loadNotifications();
  if (!notifications) return null;
  try {
    const { granted, canAskAgain } = await notifications.getPermissionsAsync();
    return { granted, canAskAgain };
  } catch {
    return null;
  }
}

export function closeChat(chatId: string): void {
  const last = openChats.lastIndexOf(chatId);
  if (last !== -1) openChats.splice(last, 1);
}

export function isChatOnScreen(chatId: string): boolean {
  if (openChats[openChats.length - 1] !== chatId) return false;
  return Platform.OS === "web" ? windowIsBeingWatched() : true;
}

function windowIsBeingWatched(): boolean {
  return document.visibilityState === "visible" && document.hasFocus();
}

export async function requestWebNotificationPermission(): Promise<void> {
  if (typeof Notification === "undefined" || Notification.permission !== "default") return;
  try {
    await Notification.requestPermission();
  } catch {
  }
}

function showWebNotification(title: string, body: string, chatId: string): void {
  if (typeof Notification === "undefined" || Notification.permission !== "granted") return;
  if (windowIsBeingWatched()) return;
  try {
    const notification = new Notification(title, { body, tag: chatId, icon: "/favicon.ico" });
    notification.onclick = () => {
      window.focus();
      notification.close();
      router.push(`/chat/${chatId}`);
    };
  } catch {
  }
}

export async function notifyInApp(title: string, body: string, chatId: string): Promise<void> {
  if (Platform.OS === "web") {
    showWebNotification(title, body, chatId);
    return;
  }
  const notifications = loadNotifications();
  if (!notifications) return;
  try {
    await notifications.scheduleNotificationAsync({
      content: { title, body, sound: "default", data: { chat_id: chatId } },
      trigger: null,
    });
  } catch {
  }
}

export async function registerForPush(): Promise<void> {
  if (Platform.OS === "web") return;
  const notifications = loadNotifications();
  if (!notifications) return;
  try {
    if (Platform.OS === "android") {
      await notifications.setNotificationChannelAsync("default", {
        name: "Messages",
        importance: notifications.AndroidImportance.HIGH,
      });
    }
    let permission = await notifications.getPermissionsAsync();
    if (!permission.granted) {
      permission = await notifications.requestPermissionsAsync();
    }
    if (!permission.granted) return;

    const projectId = Constants.expoConfig?.extra?.eas?.projectId;
    const token = (
      await notifications.getExpoPushTokenAsync(projectId ? { projectId } : undefined)
    ).data;
    await apiFetch<null>("/devices", {
      method: "POST",
      body: { push_token: token, platform: Platform.OS },
      auth: true,
    });
    currentToken = token;
  } catch {
  }
}

export async function unregisterPush(): Promise<void> {
  const token = currentToken;
  currentToken = null;
  if (!token) return;
  try {
    await apiFetch<null>("/devices", {
      method: "DELETE",
      body: { push_token: token },
      auth: true,
    });
  } catch {
  }
}
