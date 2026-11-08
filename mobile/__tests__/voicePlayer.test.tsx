import { fireEvent, render } from "@testing-library/react-native";
import { StyleSheet } from "react-native";

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: { id: "me", display_name: "Me", reading_language: "uk" } }),
}));

const mockPlayer = {
  phase: "idle" as string,
  positionMs: 0,
  durationMs: 23_400,
  toggle: jest.fn(async () => {}),
  seekTo: jest.fn(),
};

jest.mock("@/hooks/useVoicePlayer", () => ({ useVoicePlayer: () => mockPlayer }));

import { VoicePlayer, pressedFraction } from "@/components/VoicePlayer";

const show = () => render(<VoicePlayer id="att-1" contentType="audio/mp4" durationMs={23_400} />);

beforeEach(() => {
  jest.clearAllMocks();
  Object.assign(mockPlayer, { phase: "idle", positionMs: 0, unplayable: false });
});

it("shows the length from the message before anything is loaded", async () => {
  const view = await show();

  expect(view.getByTestId("voice-time").props.children).toBe("0:00 / 0:23");
});

it("shows the position against the whole length while it plays", async () => {
  Object.assign(mockPlayer, { phase: "playing", positionMs: 7_400 });

  const view = await show();

  expect(view.getByTestId("voice-time").props.children).toBe("0:07 / 0:23");
  expect(StyleSheet.flatten(view.getByTestId("voice-fill").props.style).width).toBe("32%");
});

it("starts and stops on a press of the round button", async () => {
  const view = await show();

  await fireEvent.press(view.getByTestId("voice-play"));

  expect(mockPlayer.toggle).toHaveBeenCalledTimes(1);
});

it("shows a spinner instead of the icon while it loads", async () => {
  mockPlayer.phase = "loading";

  const view = await show();

  expect(view.queryByTestId("voice-loading")).not.toBeNull();
});

it("explains a recording this phone cannot play, with no retry icon", async () => {
  mockPlayer.phase = "failed";
  (mockPlayer as { unplayable?: boolean }).unplayable = true;

  const view = await show();

  expect(view.getByTestId("voice-play-failed").props.children).toMatch(/iPhone/);
});

it("says it could not load, and the same button tries again", async () => {
  mockPlayer.phase = "failed";

  const view = await show();

  expect(view.queryByTestId("voice-play-failed")).not.toBeNull();
  await fireEvent.press(view.getByTestId("voice-play"));
  expect(mockPlayer.toggle).toHaveBeenCalledTimes(1);
});

it("seeks to where the bar was pressed", async () => {
  const view = await show();
  const track = view.getByTestId("voice-track");

  await fireEvent(track, "layout", { nativeEvent: { layout: { width: 200 } } });
  await fireEvent.press(track, { nativeEvent: { locationX: 50 } });

  expect(mockPlayer.seekTo).toHaveBeenCalledWith(0.25);
});


describe("where the bar was pressed", () => {
  it("reads a phone's own position", () => {
    expect(pressedFraction({ nativeEvent: { locationX: 50 } }, 200)).toBe(0.25);
  });

  it("works it out from the click in a browser, which has no such position", () => {
    const event = {
      nativeEvent: { clientX: 130 },
      currentTarget: { getBoundingClientRect: () => ({ left: 30 }) },
    };

    expect(pressedFraction(event, 200)).toBe(0.5);
  });

  it("gives nothing rather than a number that is not one", () => {
    expect(pressedFraction({ nativeEvent: {} }, 200)).toBeNull();
    expect(pressedFraction({ nativeEvent: { locationX: Number.NaN } }, 200)).toBeNull();
    expect(pressedFraction({ nativeEvent: { locationX: 10 } }, 0)).toBeNull();
  });

  it("stays on the bar", () => {
    expect(pressedFraction({ nativeEvent: { locationX: 900 } }, 200)).toBe(1);
    expect(pressedFraction({ nativeEvent: { locationX: -5 } }, 200)).toBe(0);
  });
});

it("is announced as a button that says retry once it failed, and the bar as a slider with its value", async () => {
  mockPlayer.phase = "failed";
  Object.assign(mockPlayer, { positionMs: 5_000 });

  const view = await show();

  expect(view.getByTestId("voice-play").props.accessibilityRole).toBe("button");
  expect(view.getByTestId("voice-play").props.accessibilityLabel).toMatch(/спроб|Retry|Повтор/i);
  expect(view.getByTestId("voice-track").props.accessibilityRole).toBe("adjustable");
  expect(view.getByTestId("voice-track").props.accessibilityValue.now).toBeGreaterThan(0);
});

it("moves the position by a tenth with the screen reader's increment and decrement", async () => {
  Object.assign(mockPlayer, { phase: "paused", positionMs: 10_000 });
  const view = await show();

  await fireEvent(view.getByTestId("voice-track"), "accessibilityAction", {
    nativeEvent: { actionName: "increment" },
  });

  expect(mockPlayer.seekTo).toHaveBeenCalledWith(expect.closeTo(10_000 / 23_400 + 0.1, 5));
});
