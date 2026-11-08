import { Platform } from "react-native";

jest.mock("@/services/config", () => ({
  API_URL: "https://verba.test/api",
  API_BASE_URL: "https://verba.test",
  SAME_ORIGIN_API: true,
  apiConfigError: null,
}));

Object.defineProperty(Platform, "OS", { value: "web", configurable: true });

const fetchMock = jest.fn(async () => ({ ok: true, status: 204 }));
(globalThis as unknown as { fetch: unknown }).fetch = fetchMock;

const { clearToken, COOKIE_SESSION, getToken, setToken } = require("@/services/token");
const { readLocal } = require("@/services/webStorage");

beforeEach(() => fetchMock.mockClear());

it("takes the cookie path when the page and the API share an origin", () => {
  expect(COOKIE_SESSION).toBe(true);
});

it("keeps no copy of the token anywhere script can reach", async () => {
  await setToken("a-real-token");

  expect(readLocal("verba.access_token")).toBeNull();
  expect(await getToken()).toBeNull();
});

it("signs out at the server, because only the server can drop the cookie", async () => {
  await clearToken();

  expect(fetchMock).toHaveBeenCalledWith("https://verba.test/api/auth/logout", {
    method: "POST",
    credentials: "same-origin",
  });
});

it("refuses to call it a sign-out when the request never arrived", async () => {
  fetchMock.mockRejectedValueOnce(new Error("offline"));

  await expect(clearToken()).rejects.toThrow();
});

it("refuses to call it a sign-out when the server turned it down", async () => {
  fetchMock.mockResolvedValueOnce({ ok: false, status: 502 } as never);

  await expect(clearToken()).rejects.toThrow();
});

it("stays quiet about storage when the page and the API share an origin", () => {
  const { tokenStorageWarning } = require("@/services/token");

  expect(tokenStorageWarning(true, true, false)).toBeNull();
  expect(tokenStorageWarning(false, false, false)).toBeNull();
  expect(tokenStorageWarning(true, false, true)).toBeNull();
});

it("says so out loud when a released web build falls back to localStorage", () => {
  const { tokenStorageWarning } = require("@/services/token");

  expect(tokenStorageWarning(true, false, false)).toContain("localStorage");
});

it("also names the part somebody will actually notice: the photos", () => {
  const { tokenStorageWarning } = require("@/services/token");

  expect(tokenStorageWarning(true, false, false)).toContain("attachments");
});
