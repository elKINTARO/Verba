import { Platform } from "react-native";

jest.mock("expo-router", () => ({ router: { push: jest.fn() } }));

import { router } from "expo-router";

import {
  closeChat,
  isChatOnScreen,
  notifyInApp,
  openChat,
  requestWebNotificationPermission,
} from "@/services/notifications";

const mockPush = router.push as unknown as jest.Mock;

type FakeInstance = { title: string; options: Record<string, any>; onclick: null | (() => void) };

let instances: FakeInstance[] = [];
const requestPermission = jest.fn(async () => "granted");

class FakeNotification {
  static permission: NotificationPermission = "granted";
  static requestPermission = requestPermission;
  onclick: null | (() => void) = null;
  close = jest.fn();
  constructor(
    public title: string,
    public options: Record<string, any>,
  ) {
    instances.push(this as unknown as FakeInstance);
  }
}

let visibility = "hidden";
let focused = false;

beforeAll(() => {
  Object.defineProperty(Platform, "OS", { value: "web", configurable: true });
  (global as any).Notification = FakeNotification;
  (global as any).document = {
    get visibilityState() {
      return visibility;
    },
    hasFocus: () => focused,
  };
  (global as any).window = { focus: jest.fn() };
});

beforeEach(() => {
  instances = [];
  mockPush.mockClear();
  requestPermission.mockClear();
  FakeNotification.permission = "granted";
  visibility = "hidden";
  focused = false;
});

it("shows a browser banner when the tab is in the background", async () => {
  await notifyInApp("Олена", "Привіт!", "chat-1");

  expect(instances).toHaveLength(1);
  expect(instances[0].title).toBe("Олена");
  expect(instances[0].options.body).toBe("Привіт!");
  expect(instances[0].options.tag).toBe("chat-1");
});

it("stays quiet while the user is looking at Verba", async () => {
  visibility = "visible";
  focused = true;

  await notifyInApp("Олена", "Привіт!", "chat-1");
  expect(instances).toHaveLength(0);
});

it("still notifies a visible but unfocused window", async () => {
  visibility = "visible";
  focused = false;

  await notifyInApp("Олена", "Привіт!", "chat-1");
  expect(instances).toHaveLength(1);
});

it("shows nothing when the user denied permission", async () => {
  FakeNotification.permission = "denied";

  await notifyInApp("Олена", "Привіт!", "chat-1");
  expect(instances).toHaveLength(0);
});

it("opens the chat when the banner is clicked", async () => {
  await notifyInApp("Олена", "Привіт!", "chat-1");
  instances[0].onclick?.();

  expect(mockPush).toHaveBeenCalledWith("/chat/chat-1");
});

it("asks for permission only while the browser has not decided", async () => {
  FakeNotification.permission = "default";
  await requestWebNotificationPermission();
  expect(requestPermission).toHaveBeenCalledTimes(1);

  requestPermission.mockClear();
  FakeNotification.permission = "denied";
  await requestWebNotificationPermission();
  FakeNotification.permission = "granted";
  await requestWebNotificationPermission();
  expect(requestPermission).not.toHaveBeenCalled();
});


it("a chat left open in a background tab is not 'being read'", () => {
  openChat("chat-1");

  visibility = "hidden";
  focused = false;
  expect(isChatOnScreen("chat-1")).toBe(false);

  visibility = "visible";
  focused = true;
  expect(isChatOnScreen("chat-1")).toBe(true);

  closeChat("chat-1");
});
