import { fireEvent, render } from "@testing-library/react-native";
import React from "react";

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: { id: "me", display_name: "Me", reading_language: "uk" } }),
}));

import { Composer } from "@/components/Composer";
import { quoteIndex, resolveQuote } from "@/components/replyQuote";
import type { Message } from "@/types/chat";

const history = (n: number): Message[] =>
  Array.from({ length: n }, (_, i) => ({
    id: `m${i}`,
    chat_id: "c1",
    sender_id: i % 2 ? "me" : "partner",
    source_lang: "uk",
    original_text: `повідомлення ${i}`,
    style: "auto",
    reply_to_id: null,
    created_at: new Date(1_700_000_000_000 + i * 1000).toISOString(),
    translated_text: null,
    deleted_at: null,
  }));

function renderComposer(props: Partial<React.ComponentProps<typeof Composer>> = {}) {
  return render(
    <Composer onSend={jest.fn(() => true)} onTyping={jest.fn()} bottomInset={0} {...props} />,
  );
}

describe("the composer keeps its draft to itself", () => {
  it("does not tell anything above it about a half-typed message", async () => {
    const onSend = jest.fn();
    const view = await renderComposer({ onSend });

    await fireEvent.changeText(view.getByPlaceholderText("Повідомлення"), "Дяк");

    expect(onSend).not.toHaveBeenCalled();
  });

  it("hands the text up on send and clears itself", async () => {
    const onSend = jest.fn(() => true);
    const view = await renderComposer({ onSend });
    const input = view.getByPlaceholderText("Повідомлення");

    await fireEvent.changeText(input, "  Дякую  ");
    await fireEvent.press(view.getByTestId("send-button"));

    expect(onSend).toHaveBeenCalledWith("Дякую", null);
    expect(view.getByPlaceholderText("Повідомлення").props.value).toBe("");
  });

  it("puts a fresh field in place after sending, so a tall one drops back to one line", async () => {
    const view = await renderComposer();
    const tall = view.getByPlaceholderText("Повідомлення");

    await fireEvent.changeText(tall, "рядок\nрядок\nрядок\nрядок");
    await fireEvent.press(view.getByTestId("send-button"));

    expect(view.getByPlaceholderText("Повідомлення")).not.toBe(tall);
  });

  it("keeps the keyboard up across that swap when you were typing", async () => {
    const view = await renderComposer();
    const input = view.getByPlaceholderText("Повідомлення");

    await fireEvent(input, "focus");
    await fireEvent.changeText(input, "рядок\nрядок");
    await fireEvent.press(view.getByTestId("send-button"));

    expect(view.getByPlaceholderText("Повідомлення").props.autoFocus).toBe(true);
  });

  it("does not raise the keyboard when it was already down", async () => {
    const view = await renderComposer();
    const input = view.getByPlaceholderText("Повідомлення");

    await fireEvent(input, "focus");
    await fireEvent.changeText(input, "рядок");
    await fireEvent(input, "blur");
    await fireEvent.press(view.getByTestId("send-button"));

    expect(view.getByPlaceholderText("Повідомлення").props.autoFocus).toBe(false);
  });

  it("keeps the same field, and the text, when the message did not leave", async () => {
    const view = await renderComposer({ onSend: jest.fn(() => false) });
    const input = view.getByPlaceholderText("Повідомлення");

    await fireEvent.changeText(input, "рядок\nрядок");
    await fireEvent.press(view.getByTestId("send-button"));

    expect(view.getByPlaceholderText("Повідомлення")).toBe(input);
  });

  it("keeps what you typed when the message never left the device", async () => {
    const onSend = jest.fn(() => false);
    const view = await renderComposer({ onSend });
    const input = view.getByPlaceholderText("Повідомлення");

    await fireEvent.changeText(input, "Це треба сьогодні");
    await fireEvent.press(view.getByTestId("send-button"));

    expect(onSend).toHaveBeenCalled();
    expect(input.props.value).toBe("Це треба сьогодні");
  });

  it("sends the same text again on a retry, rather than an empty box", async () => {
    let accept = false;
    const onSend = jest.fn(() => accept);
    const view = await renderComposer({ onSend });
    const input = view.getByPlaceholderText("Повідомлення");

    await fireEvent.changeText(input, "Дякую");
    await fireEvent.press(view.getByTestId("send-button"));
    accept = true;
    await fireEvent.press(view.getByTestId("send-button"));

    expect(onSend).toHaveBeenNthCalledWith(2, "Дякую", null);
    expect(view.getByPlaceholderText("Повідомлення").props.value).toBe("");
  });

  it("refuses to send whitespace", async () => {
    const onSend = jest.fn();
    const view = await renderComposer({ onSend });

    await fireEvent.changeText(view.getByPlaceholderText("Повідомлення"), "   ");

    await fireEvent.press(view.getByTestId("send-button"));

    expect(onSend).not.toHaveBeenCalled();
  });

  it("still reports typing, which is the one thing upstream does want", async () => {
    const onTyping = jest.fn();
    const view = await renderComposer({ onTyping });

    await fireEvent.changeText(view.getByPlaceholderText("Повідомлення"), "Д");

    expect(onTyping).toHaveBeenCalled();
  });
});

describe("resolving quotes does not scan the history per bubble", () => {
  it("answers from an index built once", () => {
    const messages = history(500);
    const index = quoteIndex(messages);

    expect(resolveQuote("m498", index, { myId: "me" })).toEqual({
      kind: "text",
      senderId: "partner",
      text: "повідомлення 498",
    });
  });

  it("agrees with the plain list it replaced", () => {
    const messages = history(50);

    for (const id of ["m0", "m7", "m49", "nope"]) {
      expect(resolveQuote(id, quoteIndex(messages), { myId: "me" })).toEqual(
        resolveQuote(id, messages, { myId: "me" }),
      );
    }
  });

  it("costs one lookup per bubble, not one pass over everything", () => {
    const messages = history(2000);
    const index = quoteIndex(messages);
    let seen = 0;
    const counting = new Map(index);
    const realGet = counting.get.bind(counting);
    counting.get = (key: string) => {
      seen += 1;
      return realGet(key);
    };

    for (let i = 0; i < 20; i++) resolveQuote(`m${i}`, counting, { myId: "me" });

    expect(seen).toBe(20);
  });
});

describe("the chat screen does not redo work on every render", () => {
  const source: string = require("fs").readFileSync(
    require("path").join(__dirname, "..", "app", "chat", "[chatId].tsx"),
    "utf8",
  );

  it("keeps the draft in the composer, not in screen state", () => {
    expect(source).toContain("<Composer");
    expect(source).not.toContain("useState(\"\")");
    expect(source).not.toContain("<TextInput");
  });

  it("builds the rows once per change, not once per render", () => {
    expect(source).toContain("useMemo(() => buildRows(");
  });

  it("resolves quotes through the index rather than the message list", () => {
    expect(source).toContain("resolveQuote(replyToId, quoteById");
    expect(source).toContain("useMemo(() => quoteIndex(");
  });
});
