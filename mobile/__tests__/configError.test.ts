function loadConfig(envUrl: string | undefined, isDev: boolean) {
  let mod!: typeof import("@/services/config");
  const previousEnv = process.env.EXPO_PUBLIC_API_URL;
  const previousDev = (globalThis as { __DEV__?: boolean }).__DEV__;
  if (envUrl === undefined) delete process.env.EXPO_PUBLIC_API_URL;
  else process.env.EXPO_PUBLIC_API_URL = envUrl;
  (globalThis as { __DEV__?: boolean }).__DEV__ = isDev;
  try {
    jest.isolateModules(() => {
      mod = require("@/services/config");
    });
  } finally {
    if (previousEnv === undefined) delete process.env.EXPO_PUBLIC_API_URL;
    else process.env.EXPO_PUBLIC_API_URL = previousEnv;
    (globalThis as { __DEV__?: boolean }).__DEV__ = previousDev;
  }
  return mod;
}

it("loading the config never throws, even for a misconfigured release build", () => {
  expect(() => loadConfig(undefined, false)).not.toThrow();
  expect(() => loadConfig("http://api.verba.example", false)).not.toThrow();
});

it("records why the build is unusable, without leaving a usable http URL", () => {
  const { apiConfigError, API_BASE_URL, WS_BASE_URL } = loadConfig(
    "http://api.verba.example",
    false,
  );

  expect(apiConfigError).toMatch(/https/);
  expect(API_BASE_URL.startsWith("https://")).toBe(true);
  expect(API_BASE_URL).not.toContain("api.verba.example");
  expect(WS_BASE_URL.startsWith("wss://")).toBe(true);
});

it("reports no error for a correctly configured release build", () => {
  const { apiConfigError, API_BASE_URL, WS_BASE_URL } = loadConfig(
    "https://api.verba.example",
    false,
  );

  expect(apiConfigError).toBeNull();
  expect(API_BASE_URL).toBe("https://api.verba.example");
  expect(WS_BASE_URL).toBe("wss://api.verba.example");
});

it("leaves development alone — http on the LAN is expected there", () => {
  const { apiConfigError, API_BASE_URL } = loadConfig("http://192.168.1.5:8000", true);

  expect(apiConfigError).toBeNull();
  expect(API_BASE_URL).toBe("http://192.168.1.5:8000");
});
