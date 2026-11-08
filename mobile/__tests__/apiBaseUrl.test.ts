import { resolveApiBaseUrl } from "@/services/config";

const DEV = true;
const RELEASE = false;

it("derives the dev address from the Expo host so a phone reaches the laptop", () => {
  expect(resolveApiBaseUrl(undefined, "192.168.1.5:8081", DEV)).toBe("http://192.168.1.5:8000");
});

it("falls back to localhost in development when there is no Expo host", () => {
  expect(resolveApiBaseUrl(undefined, undefined, DEV)).toBe("http://localhost:8000");
});

it("takes the trailing slash off an address copied out of a browser", () => {
  expect(resolveApiBaseUrl("https://verba.onrender.com/", undefined, RELEASE)).toBe(
    "https://verba.onrender.com",
  );
  expect(resolveApiBaseUrl("https://verba.onrender.com///", undefined, RELEASE)).toBe(
    "https://verba.onrender.com",
  );
});

it("an explicit URL wins over the derived one", () => {
  expect(resolveApiBaseUrl("https://api.verba.example", "192.168.1.5:8081", DEV)).toBe(
    "https://api.verba.example",
  );
});

it("accepts an https URL in a release build", () => {
  expect(resolveApiBaseUrl("https://api.verba.example", undefined, RELEASE)).toBe(
    "https://api.verba.example",
  );
});

it("refuses an http URL in a release build", () => {
  expect(() => resolveApiBaseUrl("http://api.verba.example", undefined, RELEASE)).toThrow(
    /https/,
  );
});

it("refuses the localhost fallback in a release build", () => {
  expect(() => resolveApiBaseUrl(undefined, undefined, RELEASE)).toThrow(/https/);
});

it("refuses a LAN address baked into a release build", () => {
  expect(() => resolveApiBaseUrl(undefined, "192.168.1.5:8081", RELEASE)).toThrow(/https/);
});


it("reads its own origin when the page is served by the backend", () => {
  expect(resolveApiBaseUrl(undefined, undefined, RELEASE, "https://demo.trycloudflare.com")).toBe(
    "https://demo.trycloudflare.com",
  );
});

it("an explicit URL still wins over the serving origin", () => {
  expect(
    resolveApiBaseUrl("https://api.verba.example", undefined, RELEASE, "https://demo.example"),
  ).toBe("https://api.verba.example");
});

it("ignores the serving origin in development", () => {
  expect(resolveApiBaseUrl(undefined, "192.168.1.5:8081", DEV, "http://localhost:8081")).toBe(
    "http://192.168.1.5:8000",
  );
});

it("refuses a cleartext serving origin", () => {
  expect(() => resolveApiBaseUrl(undefined, undefined, RELEASE, "http://demo.example")).toThrow(
    /https/,
  );
});

it("accepts http on localhost, which browsers treat as a secure context", () => {
  expect(resolveApiBaseUrl(undefined, undefined, RELEASE, "http://localhost:8000")).toBe(
    "http://localhost:8000",
  );
});
