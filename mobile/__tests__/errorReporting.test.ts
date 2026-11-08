const mockInit = jest.fn();
const mockCaptureException = jest.fn();

jest.mock("@sentry/react-native", () => ({
  init: mockInit,
  captureException: mockCaptureException,
}));

function load() {
  let mod: typeof import("@/services/errorReporting");
  jest.isolateModules(() => {
    mod = require("@/services/errorReporting");
  });
  return mod!;
}

function initWith(dsn: string | undefined) {
  const previous = process.env.EXPO_PUBLIC_SENTRY_DSN;
  if (dsn === undefined) delete process.env.EXPO_PUBLIC_SENTRY_DSN;
  else process.env.EXPO_PUBLIC_SENTRY_DSN = dsn;
  const mod = load();
  mod.initErrorReporting();
  process.env.EXPO_PUBLIC_SENTRY_DSN = previous;
  return mod;
}

beforeEach(() => {
  mockInit.mockClear();
  mockCaptureException.mockClear();
});

it("stays off when no DSN is configured", () => {
  initWith(undefined);
  expect(mockInit).not.toHaveBeenCalled();
});

it("never sends user identity", () => {
  initWith("https://key@sentry.example/1");
  expect(mockInit).toHaveBeenCalledTimes(1);
  expect(mockInit.mock.calls[0][0].sendDefaultPii).toBe(false);
});

it("drops the breadcrumb categories that would carry conversation data", () => {
  initWith("https://key@sentry.example/1");
  const { beforeBreadcrumb } = mockInit.mock.calls[0][0];

  expect(beforeBreadcrumb({ category: "console", message: "привіт" })).toBeNull();
  expect(beforeBreadcrumb({ category: "xhr", data: { url: "/users?search=Іван" } })).toBeNull();
  expect(beforeBreadcrumb({ category: "fetch" })).toBeNull();
  expect(beforeBreadcrumb({ category: "http" })).toBeNull();

  const navigation = { category: "navigation" };
  expect(beforeBreadcrumb(navigation)).toBe(navigation);
});

it("reports handled errors with their tags once started", () => {
  const mod = initWith("https://key@sentry.example/1");
  const error = new Error("handler blew up");

  mod.reportError(error, { frame_type: "message.new" });

  expect(mockCaptureException).toHaveBeenCalledWith(error, {
    tags: { frame_type: "message.new" },
  });
});

it("is a no-op before init, so a DSN-less build reports nothing", () => {
  const mod = initWith(undefined);
  mod.reportError(new Error("boom"), { frame_type: "message.new" });
  expect(mockCaptureException).not.toHaveBeenCalled();
});
