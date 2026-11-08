import { fireEvent, render, within } from "@testing-library/react-native";
import React from "react";
import { StyleSheet } from "react-native";

import { MessageBubble } from "@/components/MessageBubble";
import { lightColors } from "@/constants/theme";

jest.mock("@/i18n/useT", () => ({
  useT: () => (key: string) => key,
  useUiLang: () => "uk",
}));

const AT = "2026-07-21T14:28:00.000Z";

it("shows the translation, not the original, for an incoming message", async () => {
  const view = await render(
    <MessageBubble
      text="Bonjour ! Tu es déjà à Lviv ?"
      translatedText="Привіт! Ти вже у Львові?"
      sourceLang="fr"
      createdAt={AT}
      own={false}
    />,
  );

  expect(view.getByText("Привіт! Ти вже у Львові?")).toBeTruthy();
  expect(view.queryByText("Bonjour ! Tu es déjà à Lviv ?")).toBeNull();
  expect(view.getByText(/show_original/)).toBeTruthy();
});

it("reveals the original alongside the translation, naming its language", async () => {
  const view = await render(
    <MessageBubble
      text="Génial ! On se retrouve près de la place Rynok à 15 h ?"
      translatedText="Чудово! Зустрінемось біля площі Ринок о 15:00?"
      sourceLang="fr"
      createdAt={AT}
      own={false}
    />,
  );

  await fireEvent.press(view.getByText(/show_original/));

  expect(view.getByText("Génial ! On se retrouve près de la place Rynok à 15 h ?")).toBeTruthy();
  expect(view.getByText("Чудово! Зустрінемось біля площі Ринок о 15:00?")).toBeTruthy();
  expect(view.getByText(/ФРАНЦУЗЬКА/)).toBeTruthy();
  expect(view.getByText(/hide_original/)).toBeTruthy();
});

it("puts the translation chip inside the bubble, under the text, naming the source language", async () => {
  const view = await render(
    <MessageBubble
      text="Bonjour !"
      translatedText="Привіт!"
      sourceLang="fr"
      createdAt={AT}
      own={false}
    />,
  );

  expect(within(view.getByTestId("message-bubble")).getByTestId("translation-chip")).toBeTruthy();
  expect(view.getByText(/translated_from французька · show_original/)).toBeTruthy();
});

it("never translates your own words back to you", async () => {
  const view = await render(
    <MessageBubble
      text="Мені підходить."
      translatedText="Ça me va."
      sourceLang="uk"
      targetLang="fr"
      createdAt={AT}
      own
    />,
  );

  expect(view.getByText("Мені підходить.")).toBeTruthy();
  expect(view.queryByText("Ça me va.")).toBeNull();
  expect(view.queryByText(/show_original/)).toBeNull();
});

it("tells you which language your message was delivered in", async () => {
  const view = await render(
    <MessageBubble text="Привіт" sourceLang="uk" targetLang="fr" createdAt={AT} own />,
  );

  expect(view.getByText("→ французька")).toBeTruthy();
});

it("says nothing about translation when the reader shares your language", async () => {
  const view = await render(
    <MessageBubble text="Привіт" sourceLang="uk" targetLang="uk" createdAt={AT} own />,
  );

  expect(view.queryByText(/^→ /)).toBeNull();
});

it("offers Translate for history with nothing queued", async () => {
  const onTranslate = jest.fn();
  const view = await render(
    <MessageBubble
      text="Bonjour"
      sourceLang="fr"
      createdAt={AT}
      own={false}
      onTranslate={onTranslate}
    />,
  );

  await fireEvent.press(view.getByText("action_translate"));
  expect(onTranslate).toHaveBeenCalled();
});

it("shows a spinner state only while something is actually queued", async () => {
  const view = await render(
    <MessageBubble text="Bonjour" sourceLang="fr" createdAt={AT} own={false} translating />,
  );

  expect(view.getByText("translating")).toBeTruthy();
  expect(view.queryByText("action_translate")).toBeNull();
});

it("renders a tombstone with no text and no translation controls", async () => {
  const view = await render(
    <MessageBubble
      text=""
      translatedText="це не має з'явитися"
      sourceLang="fr"
      createdAt={AT}
      own={false}
      deleted
    />,
  );

  expect(view.getByText("message_deleted")).toBeTruthy();
  expect(view.queryByText("це не має з'явитися")).toBeNull();
  expect(view.queryByText(/show_original/)).toBeNull();
});

it("keeps a failed message on screen with a way to resend it", async () => {
  const onRetry = jest.fn();
  const view = await render(
    <MessageBubble text="Hi boy" createdAt={AT} own failed onRetry={onRetry} />,
  );

  expect(view.getByText("Hi boy")).toBeTruthy();
  expect(view.getByText("not_sent")).toBeTruthy();
  await fireEvent.press(view.getByText("action_retry"));
  expect(onRetry).toHaveBeenCalled();
});

describe("realtime translation OFF (preferOriginal)", () => {
  const incoming = {
    text: "Bonjour ! Tu es déjà à Lviv ?",
    translatedText: "Привіт! Ти вже у Львові?",
    sourceLang: "fr",
    createdAt: AT,
    own: false,
    preferOriginal: true,
  };

  it("defaults the bubble to the ORIGINAL even when a translation exists", async () => {
    const view = await render(<MessageBubble {...incoming} />);

    expect(view.getByText("Bonjour ! Tu es déjà à Lviv ?")).toBeTruthy();
    expect(view.queryByText("Привіт! Ти вже у Львові?")).toBeNull();
    expect(view.getByText(/show_translation/)).toBeTruthy();
  });

  it("reveals the stored translation on demand and hides it again", async () => {
    const view = await render(<MessageBubble {...incoming} />);

    await fireEvent.press(view.getByText(/show_translation/));
    expect(view.getByText("Привіт! Ти вже у Львові?")).toBeTruthy();
    expect(view.getByText("Bonjour ! Tu es déjà à Lviv ?")).toBeTruthy();

    await fireEvent.press(view.getByText(/hide_translation/));
    expect(view.queryByText("Привіт! Ти вже у Львові?")).toBeNull();
  });

  it("a manual Translate press opens the box so the result shows on arrival", async () => {
    const onTranslate = jest.fn();
    const view = await render(
      <MessageBubble
        text="Bonjour !"
        translatedText={null}
        sourceLang="fr"
        createdAt={AT}
        own={false}
        preferOriginal
        onTranslate={onTranslate}
      />,
    );

    await fireEvent.press(view.getByText("action_translate"));
    expect(onTranslate).toHaveBeenCalled();

    await view.rerender(
      <MessageBubble
        text="Bonjour !"
        translatedText="Привіт!"
        sourceLang="fr"
        createdAt={AT}
        own={false}
        preferOriginal
      />,
    );
    expect(view.getByText("Привіт!")).toBeTruthy();
  });
});

describe("jump highlight", () => {
  const props = { text: "Тест", createdAt: AT, own: false } as const;
  const flat = (style: unknown): Record<string, unknown> =>
    (StyleSheet.flatten(style as never) as Record<string, unknown> | undefined) ?? {};

  it("tints the whole row, so the eye lands on the right message", async () => {
    const lit = await render(<MessageBubble {...props} highlighted />);
    const plain = await render(<MessageBubble {...props} />);

    const band = lit.getByTestId("message-row-highlight");
    expect(flat(band.props.style).backgroundColor).toBeTruthy();
    expect(flat(band.props.style)).toMatchObject({ left: 0, right: 0, top: 0, bottom: 0 });
    expect(plain.queryByTestId("message-row-highlight")).toBeNull();
  });

  it("does not swallow taps meant for the message underneath", async () => {
    const lit = await render(<MessageBubble {...props} highlighted />);
    expect(lit.getByTestId("message-row-highlight").props.pointerEvents).toBe("none");
  });

  it("leaves the bubble itself untouched, so the message does not grow", async () => {
    const lit = await render(<MessageBubble {...props} highlighted />);
    const plain = await render(<MessageBubble {...props} />);

    expect(flat(lit.getByTestId("message-bubble").props.style)).toEqual(
      flat(plain.getByTestId("message-bubble").props.style),
    );
  });

  it("highlights a deleted message too, since a quote can jump to one", async () => {
    const lit = await render(<MessageBubble {...props} deleted highlighted />);
    expect(lit.getByTestId("message-row-highlight")).toBeTruthy();
  });
});

describe("the colours of the two sides", () => {
  const fill = (view: Awaited<ReturnType<typeof render>>) =>
    StyleSheet.flatten(view.getByTestId("message-bubble").props.style);

  it("paints my bubble in the soft blue of the mockup, with no ring in the style's colour", async () => {
    const view = await render(
      <MessageBubble text="Надішли звіт" createdAt="2026-09-24T10:00:00Z" own />,
    );

    expect(fill(view).backgroundColor).toBe(lightColors.bubbleOwn);
    expect(view.queryByTestId("bubble-outline")).toBeNull();
  });

  it("paints theirs white with a hairline border", async () => {
    const view = await render(
      <MessageBubble text="Надішли звіт" createdAt="2026-09-24T10:00:00Z" own={false} />,
    );

    expect(fill(view)).toMatchObject({
      backgroundColor: lightColors.bubbleOther,
      borderColor: lightColors.bubbleOtherBorder,
    });
  });
});
