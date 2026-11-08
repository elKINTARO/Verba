import * as Notifications from "expo-notifications";

import { registerForPush, unregisterPush } from "@/services/notifications";
import { apiFetch } from "@/services/api";

jest.mock("@/services/api", () => ({ apiFetch: jest.fn(async () => null) }));

const mockedFetch = apiFetch as jest.Mock;
const perms = Notifications.getPermissionsAsync as jest.Mock;
const request = Notifications.requestPermissionsAsync as jest.Mock;

beforeEach(() => {
  mockedFetch.mockClear();
  mockedFetch.mockResolvedValue(null);
  perms.mockResolvedValue({ granted: true });
  request.mockResolvedValue({ granted: true });
});

it("registers the token with the backend when permission is granted", async () => {
  await registerForPush();

  expect(mockedFetch).toHaveBeenCalledWith("/devices", {
    method: "POST",
    body: { push_token: "ExponentPushToken[jest]", platform: expect.any(String) },
    auth: true,
  });
});

it("does not touch the API when the user denies permission", async () => {
  perms.mockResolvedValue({ granted: false });
  request.mockResolvedValue({ granted: false });

  await registerForPush();
  expect(mockedFetch).not.toHaveBeenCalled();
});

it("logout unregisters the registered token exactly once", async () => {
  await registerForPush();
  mockedFetch.mockClear();

  await unregisterPush();
  expect(mockedFetch).toHaveBeenCalledWith("/devices", {
    method: "DELETE",
    body: { push_token: "ExponentPushToken[jest]" },
    auth: true,
  });

  mockedFetch.mockClear();
  await unregisterPush();
  expect(mockedFetch).not.toHaveBeenCalled();
});

it("does not remember a token the backend rejected", async () => {
  mockedFetch.mockRejectedValueOnce(new Error("500"));
  await registerForPush();

  mockedFetch.mockClear();
  await unregisterPush();
  expect(mockedFetch).not.toHaveBeenCalled();
});
