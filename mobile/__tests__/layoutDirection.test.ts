jest.mock("expo-updates", () => ({
  __esModule: true,
  reloadAsync: jest.fn(() => Promise.resolve()),
}));

type Direction = typeof import("@/services/layoutDirection");

let manager: { allowRTL: jest.Mock; forceRTL: jest.Mock };
let reload: jest.Mock;

function loadWith(rtl: boolean): Direction {
  jest.resetModules();
  const { I18nManager } = require("react-native");
  Object.defineProperty(I18nManager, "isRTL", { value: rtl, configurable: true });
  manager = {
    allowRTL: jest.spyOn(I18nManager, "allowRTL").mockImplementation(() => {}) as jest.Mock,
    forceRTL: jest.spyOn(I18nManager, "forceRTL").mockImplementation(() => {}) as jest.Mock,
  };
  reload = require("expo-updates").reloadAsync;
  reload.mockClear();
  return require("@/services/layoutDirection");
}

afterEach(() => jest.restoreAllMocks());

it("turns the app right to left for Arabic and reloads once", () => {
  loadWith(false).applyLayoutDirection("ar");

  expect(manager.forceRTL).toHaveBeenCalledWith(true);
  expect(reload).toHaveBeenCalledTimes(1);
});

it("turns an Arabic phone back to left to right for someone who reads Ukrainian", () => {
  loadWith(true).applyLayoutDirection("uk");

  expect(manager.allowRTL).toHaveBeenCalledWith(false);
  expect(manager.forceRTL).toHaveBeenCalledWith(false);
  expect(reload).toHaveBeenCalledTimes(1);
});

it.each([
  [false, "uk"],
  [true, "ar"],
])("does not reload when the direction is already right (rtl=%s, %s)", (rtl, lang) => {
  loadWith(rtl).applyLayoutDirection(lang);

  expect(manager.forceRTL).not.toHaveBeenCalled();
  expect(reload).not.toHaveBeenCalled();
});

it("reads the direction of a text from its first letter that has one", () => {
  const { textDirection } = loadWith(false);

  expect(textDirection("مرحبا Verba")).toBe("rtl");
  expect(textDirection("12:30 привіт")).toBe("ltr");
  expect(textDirection("Verba مرحبا")).toBe("ltr");
});

it("falls back to the layout's direction for text with no letters", () => {
  expect(loadWith(false).textDirection("👍 12")).toBe("ltr");
  expect(loadWith(true).textDirection("👍 12")).toBe("rtl");
});

it("measures a bubble from the right edge in a right to left layout", () => {
  expect(loadWith(false).mirrorX(40, 100, 400)).toBe(40);
  expect(loadWith(true).mirrorX(40, 100, 400)).toBe(260);
});

it("leaves a phone's own layout direction alone", () => {
  expect(loadWith(true).WEB_DIRECTION_PROPS).toEqual({});
});

it("points back and reply arrows the other way in a right to left layout", () => {
  // The Verba set draws both pointing left and turns them over in a mirrored layout.
  expect(loadWith(true).BACK_ICON).toBe("back");
  expect(loadWith(true).REPLY_ICON).toBe("reply");
  expect(loadWith(false).MIRROR_ICONS).toBe(false);
  expect(loadWith(true).MIRROR_ICONS).toBe(true);
  expect(loadWith(true).FORWARD_ICON).toBe("chevron-back");
});

it("says whether the layout runs right to left", () => {
  expect(loadWith(false).RTL_LAYOUT).toBe(false);
  expect(loadWith(true).RTL_LAYOUT).toBe(true);
});

it("tells drawn icons to mirror in a right to left layout only", () => {
  expect(loadWith(false).MIRROR_ICONS).toBe(false);
  expect(loadWith(true).MIRROR_ICONS).toBe(true);
});

it("hands the message menu a mirrored bubble in a right to left layout", () => {
  loadWith(true);
  const { Dimensions } = require("react-native");
  const { measureInWindow } = jest.requireActual("@/services/measure");
  const node = { measureInWindow: (done: Function) => done(40, 10, 100, 30) };
  const then = jest.fn();

  measureInWindow(node, then);

  const width = Dimensions.get("window").width;
  expect(then).toHaveBeenCalledWith({ x: width - 140, y: 10, width: 100, height: 30 });
});

describe("on the web", () => {
  let stored: Record<string, string>;
  let page: { dir: string; lang: string };
  let styles: string[];
  let reloadPage: jest.Mock;

  function loadWeb(storedDir?: string): Direction {
    jest.resetModules();
    stored = storedDir ? { "verba.dir": storedDir } : {};
    page = { dir: "", lang: "" };
    styles = [];
    reloadPage = jest.fn();
    Object.assign(globalThis, {
      document: {
        documentElement: page,
        head: { appendChild: (node: { textContent: string }) => styles.push(node.textContent) },
        createElement: () => ({ textContent: "" }),
      },
      location: { reload: reloadPage },
    });
    jest.doMock("@/services/webStorage", () => ({
      readLocal: (key: string) => stored[key] ?? null,
      writeLocal: (key: string, value: string) => {
        stored[key] = value;
      },
    }));
    require("react-native").Platform.OS = "web";
    return require("@/services/layoutDirection");
  }

  afterEach(() => {
    require("react-native").Platform.OS = "ios";
    delete (globalThis as Record<string, unknown>).document;
    delete (globalThis as Record<string, unknown>).location;
  });

  it("remembers Arabic, turns the page right to left and reloads it once", () => {
    loadWeb().applyLayoutDirection("ar");

    expect(stored["verba.dir"]).toBe("rtl");
    expect(reloadPage).toHaveBeenCalledTimes(1);
  });

  it("opens right to left straight away after that reload, arrows turned", () => {
    const direction = loadWeb("rtl");
    direction.applyLayoutDirection("ar");

    expect(page.dir).toBe("rtl");
    expect(page.lang).toBe("ar");
    expect(reloadPage).not.toHaveBeenCalled();
    expect(direction.MIRROR_ICONS).toBe(true);
  });

  it("tells react-native-web the direction, which it uses for every computed start and end", () => {
    expect(loadWeb("rtl").WEB_DIRECTION_PROPS).toEqual({ dir: "rtl" });
    expect(loadWeb("ltr").WEB_DIRECTION_PROPS).toEqual({ dir: "ltr" });
  });

  it("aligns interface text to the page's side, not to its own letters", () => {
    loadWeb("rtl");

    expect(styles.join("")).toContain("text-align: match-parent");
  });

  it("keeps a bubble's text on the side its own language reads from", () => {
    const { contentDirection } = loadWeb("rtl");

    expect(contentDirection("Привіт")).toMatchObject({ textAlign: "left" });
    expect(contentDirection("مرحبا")).toMatchObject({ textAlign: "right" });
  });
});

it("lays nothing out by left and right, which the web does not mirror", () => {
  const fs = require("fs");
  const path = require("path");
  const physical = new RegExp(
    [
      String.raw`\b(?:margin|padding)(?:Left|Right)\b`,
      String.raw`\bborder(?:Left|Right)(?:Width|Color)\b`,
      String.raw`\bborderBottom(?:Left|Right)Radius\b`,
      String.raw`^\s*(?:left|right):\s*[-\d]`,
    ].join("|"),
  );
  const files: string[] = [];
  const walk = (dir: string) => {
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      const full = path.join(dir, entry.name);
      if (entry.isDirectory()) walk(full);
      else if (full.endsWith(".tsx")) files.push(full);
    }
  };
  const root = path.resolve(__dirname, "..");
  walk(path.join(root, "app"));
  walk(path.join(root, "components"));

  const offenders = files.flatMap((file) =>
    fs
      .readFileSync(file, "utf8")
      .split("\n")
      .map((line: string, i: number) =>
        physical.test(line) ? `${path.relative(root, file)}:${i + 1}` : null,
      )
      .filter(Boolean),
  );
  expect(offenders).toEqual([]);
});

it("draws every switch with ToggleRow, whose colours follow the theme", () => {
  const fs = require("fs");
  const path = require("path");
  const root = path.resolve(__dirname, "..");
  const offenders: string[] = [];
  const walk = (dir: string) => {
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      const full = path.join(dir, entry.name);
      if (entry.isDirectory()) walk(full);
      else if (full.endsWith(".tsx") && /<Switch\b/.test(fs.readFileSync(full, "utf8"))) {
        offenders.push(path.relative(root, full));
      }
    }
  };
  walk(path.join(root, "app"));
  walk(path.join(root, "components"));
  expect(offenders).toEqual([]);
});
