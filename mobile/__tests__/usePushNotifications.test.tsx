import { renderHook, waitFor } from "@testing-library/react-native";
import * as Notifications from "expo-notifications";

import { usePushNotifications } from "@/hooks/usePushNotifications";

const mockPush = jest.fn();
jest.mock("expo-router", () => ({ useRouter: () => ({ push: mockPush }) }));
jest.mock("@/hooks/useAuth", () => ({ useSession: () => ({ data: { id: "u1" } }) }));

beforeEach(() => {
  mockPush.mockReset();
  (Notifications.getLastNotificationResponseAsync as jest.Mock).mockReset();
  (Notifications.clearLastNotificationResponse as jest.Mock).mockReset();
});

it("opens the message reports when an administrator taps the new-report push", async () => {
  (Notifications.getLastNotificationResponseAsync as jest.Mock).mockResolvedValue({
    notification: { request: { content: { data: { kind: "content_report" } } } },
  });

  renderHook(() => usePushNotifications());

  await waitFor(() => expect(mockPush).toHaveBeenCalledWith("/admin/content-reports"));
});

it("still prefers nothing but the reports when a push says both", async () => {
  (Notifications.getLastNotificationResponseAsync as jest.Mock).mockResolvedValue({
    notification: {
      request: { content: { data: { kind: "content_report", chat_id: CHAT_42 } } },
    },
  });

  renderHook(() => usePushNotifications());

  await waitFor(() => expect(mockPush).toHaveBeenCalledTimes(1));
  expect(mockPush).toHaveBeenCalledWith("/admin/content-reports");
});

const CHAT_42 = "42424242-4f89-11d3-9a0c-0305e82c3301";

it("routes to the chat when the app was launched from a notification", async () => {
  (Notifications.getLastNotificationResponseAsync as jest.Mock).mockResolvedValue({
    notification: { request: { content: { data: { chat_id: CHAT_42 } } } },
  });

  renderHook(() => usePushNotifications());

  await waitFor(() => expect(mockPush).toHaveBeenCalledWith(`/chat/${CHAT_42}`));
});

it("consumes the launch response, so a later sign-in is not dragged into that chat", async () => {
  (Notifications.getLastNotificationResponseAsync as jest.Mock).mockResolvedValue({
    notification: { request: { content: { data: { chat_id: CHAT_42 } } } },
  });

  renderHook(() => usePushNotifications());

  await waitFor(() => expect(Notifications.clearLastNotificationResponse).toHaveBeenCalled());
});

it("clears nothing when there was no launch response", async () => {
  (Notifications.getLastNotificationResponseAsync as jest.Mock).mockResolvedValue(null);

  renderHook(() => usePushNotifications());

  await waitFor(() =>
    expect(Notifications.getLastNotificationResponseAsync).toHaveBeenCalled(),
  );
  expect(Notifications.clearLastNotificationResponse).not.toHaveBeenCalled();
});

it("does not navigate when the app was not launched from a notification", async () => {
  (Notifications.getLastNotificationResponseAsync as jest.Mock).mockResolvedValue(null);

  renderHook(() => usePushNotifications());

  await waitFor(() =>
    expect(Notifications.getLastNotificationResponseAsync).toHaveBeenCalled(),
  );
  expect(mockPush).not.toHaveBeenCalled();
});

it("ignores a chat id that is not a real chat id", async () => {
  (Notifications.getLastNotificationResponseAsync as jest.Mock).mockResolvedValue({
    notification: { request: { content: { data: { chat_id: "../(app)/settings" } } } },
  });

  renderHook(() => usePushNotifications());

  await waitFor(() =>
    expect(Notifications.getLastNotificationResponseAsync).toHaveBeenCalled(),
  );
  expect(mockPush).not.toHaveBeenCalled();
});

it("routes on a well-formed chat id", async () => {
  const id = "3f2504e0-4f89-11d3-9a0c-0305e82c3301";
  (Notifications.getLastNotificationResponseAsync as jest.Mock).mockResolvedValue({
    notification: { request: { content: { data: { chat_id: id } } } },
  });

  renderHook(() => usePushNotifications());

  await waitFor(() => expect(mockPush).toHaveBeenCalledWith(`/chat/${id}`));
});
