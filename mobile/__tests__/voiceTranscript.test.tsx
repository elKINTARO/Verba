import { fireEvent, render } from "@testing-library/react-native";
import React from "react";

let mockUser: { reading_language: string; understood_languages: string[] };

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: mockUser }),
}));

jest.mock("@/i18n/useT", () => ({
  useT: () => (key: string) => key,
  useUiLang: () => "uk",
}));

import { VoiceTranscript } from "@/components/VoiceTranscript";
import { voiceTextState, type VoiceTextInput } from "@/services/voiceText";
import type { VoiceTranscript as Transcript } from "@/types/attachment";

const done = (language: string, text = "hello"): Transcript => ({ status: "done", language, text });

const handlers = () => ({ onShow: jest.fn(), onRetry: jest.fn(), onTranslate: jest.fn() });

async function mount(props: Partial<React.ComponentProps<typeof VoiceTranscript>> = {}) {
  const h = handlers();
  const view = await render(
    <VoiceTranscript transcript={null} sourceLang="en" {...h} {...props} />,
  );
  return Object.assign(view, h);
}

async function open(props: Partial<React.ComponentProps<typeof VoiceTranscript>> = {}) {
  const view = await mount(props);
  await fireEvent.press(view.getByTestId("voice-text-show"));
  return view;
}

beforeEach(() => {
  mockUser = { reading_language: "uk", understood_languages: [] };
});

describe("VoiceTranscript", () => {
  it("starts collapsed with only the button", async () => {
    const view = await mount({ transcript: done("en") });
    expect(view.getByText("voice_show_text")).toBeTruthy();
    expect(view.queryByTestId("voice-text")).toBeNull();
  });

  it("asks the server and shows transcribing when nothing is transcribed yet", async () => {
    const view = await open();
    expect(view.onShow).toHaveBeenCalledTimes(1);
    expect(view.getByText("voice_transcribing")).toBeTruthy();
  });

  it("does not ask when the transcript is ready and the reader needs no translation", async () => {
    mockUser = { reading_language: "uk", understood_languages: ["en"] };
    const view = await open({ transcript: done("en") });
    expect(view.onShow).not.toHaveBeenCalled();
    expect(view.getByTestId("voice-text-original")).toBeTruthy();
    expect(view.queryByTestId("voice-text-translation")).toBeNull();
  });

  it("offers translate for a language the reader only understands", async () => {
    mockUser = { reading_language: "uk", understood_languages: ["en"] };
    const view = await open({ transcript: done("en") });
    await fireEvent.press(view.getByTestId("voice-text-translate"));
    expect(view.onTranslate).toHaveBeenCalledTimes(1);
  });

  it("has no translate button for the reading language itself", async () => {
    const view = await open({ transcript: done("uk") });
    expect(view.queryByTestId("voice-text-translate")).toBeNull();
    expect(view.queryByTestId("voice-text-translation")).toBeNull();
    expect(view.onShow).not.toHaveBeenCalled();
  });

  it("orders the translation once when the transcript is done but untranslated", async () => {
    const view = await open({ transcript: done("en") });
    expect(view.onShow).toHaveBeenCalledTimes(1);
    expect(view.getByTestId("voice-text-original")).toBeTruthy();
    expect(view.getByText("translating")).toBeTruthy();
  });

  it("does not order again while the translation is already pending", async () => {
    const view = await open({ transcript: done("en"), translationPending: true });
    expect(view.onShow).not.toHaveBeenCalled();
    expect(view.getByText("translating")).toBeTruthy();
  });

  it("shows the translation below the original", async () => {
    const view = await open({ transcript: done("en"), translatedText: "привіт" });
    const tree = JSON.stringify(view.toJSON());
    expect(tree.indexOf("hello")).toBeGreaterThan(-1);
    expect(tree.indexOf("привіт")).toBeGreaterThan(tree.indexOf("hello"));
    expect(view.getByTestId("voice-text-translation")).toBeTruthy();
  });

  it("shows empty without a retry", async () => {
    const view = await open({ transcript: { status: "empty" } });
    expect(view.getByText("voice_empty")).toBeTruthy();
    expect(view.queryByTestId("voice-text-retry")).toBeNull();
  });

  it("retries a failed transcript", async () => {
    const view = await open({ transcript: { status: "failed", failure: "transcription_unavailable" } });
    await fireEvent.press(view.getByTestId("voice-text-retry"));
    expect(view.onRetry).toHaveBeenCalledTimes(1);
  });

  it("keeps a transcript that was already there when a later try fails", async () => {
    const view = await open({ transcript: { status: "failed", failure: "x", language: "en", text: "hello" } });
    expect(view.getByText("hello")).toBeTruthy();
    expect(view.getByTestId("voice-text-retry")).toBeTruthy();
  });

  it("offers no retry for a final failure", async () => {
    const view = await open({ transcript: { status: "failed", failure: "voice_too_long" } });
    expect(view.getByText("voice_transcribe_failed")).toBeTruthy();
    expect(view.queryByTestId("voice-text-retry")).toBeNull();
  });

  it("shows the budget message without a button", async () => {
    const view = await open({ budgetSpent: true });
    expect(view.getByText("voice_budget_spent")).toBeTruthy();
    expect(view.queryByTestId("voice-text-retry")).toBeNull();
  });

  it("keeps the original and retries the translation when it failed", async () => {
    const view = await open({ transcript: done("en"), translationFailed: true });
    expect(view.getByTestId("voice-text-original")).toBeTruthy();
    await fireEvent.press(view.getByTestId("voice-text-retry"));
    expect(view.onTranslate).toHaveBeenCalledTimes(1);
    expect(view.onRetry).not.toHaveBeenCalled();
  });

  it("collapses on hide and expands again without another request", async () => {
    const view = await open({ transcript: done("en"), translatedText: "привіт" });
    await fireEvent.press(view.getByTestId("voice-text-hide"));
    expect(view.queryByTestId("voice-text")).toBeNull();
    await fireEvent.press(view.getByTestId("voice-text-show"));
    expect(view.getByTestId("voice-text-translation")).toBeTruthy();
    expect(view.onShow).not.toHaveBeenCalled();
  });

  it("gives Arabic text its own direction under a Ukrainian interface", async () => {
    const view = await open({ transcript: done("ar", "مرحبا") });
    const text = view.getByText("مرحبا");
    const style = Object.assign({}, ...[text.props.style].flat(5));
    expect(style.writingDirection).toBe("rtl");
  });
});

describe("voiceTextState", () => {
  const base: VoiceTextInput = {
    expanded: true,
    transcript: done("en"),
    user: { reading_language: "uk", understood_languages: [] },
    sourceLang: "en",
    translatedText: null,
    translationPending: false,
    translationFailed: false,
    budgetSpent: false,
  };

  it("falls back to the message language when the transcript has none", async () => {
    const state = voiceTextState({
      ...base,
      transcript: { status: "done", text: "x" },
      sourceLang: "uk",
    });
    expect(state).toBe("original_only");
  });

  it("keeps a finished transcript visible when the budget is spent", async () => {
    expect(voiceTextState({ ...base, budgetSpent: true })).toBe("translating");
  });

  it("never expands unless asked", async () => {
    expect(voiceTextState({ ...base, expanded: false })).toBe("collapsed");
  });
});
