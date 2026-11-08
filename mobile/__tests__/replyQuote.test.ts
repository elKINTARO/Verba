import { resolveQuote, type QuotableMessage } from "@/components/replyQuote";

const ME = "me";
const THEM = "them";

function msg(over: Partial<QuotableMessage> = {}): QuotableMessage {
  return {
    id: "m1",
    sender_id: THEM,
    original_text: "Глянеш документ?",
    translated_text: "Can you look at the document?",
    deleted_at: null,
    ...over,
  };
}

it("draws no quote for a message that answers nothing", () => {
  expect(resolveQuote(null, [msg()], { myId: ME })).toBeNull();
  expect(resolveQuote(undefined, [msg()], { myId: ME })).toBeNull();
});

it("quotes the other person in the reader's own language", () => {
  const quote = resolveQuote("m1", [msg()], { myId: ME });
  expect(quote).toEqual({ kind: "text", senderId: THEM, text: "Can you look at the document?" });
});

it("falls back to the original when the translation has not arrived yet", () => {
  const quote = resolveQuote("m1", [msg({ translated_text: null })], { myId: ME });
  expect(quote).toEqual({ kind: "text", senderId: THEM, text: "Глянеш документ?" });
});

it("quotes your own words as you wrote them", () => {
  const quote = resolveQuote("m1", [msg({ sender_id: ME })], { myId: ME });
  expect(quote).toEqual({ kind: "text", senderId: ME, text: "Глянеш документ?" });
});

it("respects a reader who turned real-time translation off", () => {
  const quote = resolveQuote("m1", [msg()], { myId: ME, preferOriginal: true });
  expect(quote).toEqual({ kind: "text", senderId: THEM, text: "Глянеш документ?" });
});

it("reports a deleted target instead of quoting text that was withdrawn", () => {
  const quote = resolveQuote("m1", [msg({ deleted_at: "2026-07-30T10:00:00Z" })], { myId: ME });
  expect(quote).toEqual({ kind: "deleted", senderId: THEM });
});

it("reports a target outside the loaded pages rather than rendering an empty quote", () => {
  expect(resolveQuote("not-loaded", [msg()], { myId: ME })).toEqual({ kind: "missing" });
});

it("picks the right message out of several", () => {
  const messages = [msg({ id: "a", original_text: "A" }), msg({ id: "b", original_text: "B" })];
  const quote = resolveQuote("b", messages, { myId: ME, preferOriginal: true });
  expect(quote).toMatchObject({ text: "B" });
});
