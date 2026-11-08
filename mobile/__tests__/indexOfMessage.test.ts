import { buildRows, indexOfMessage } from "@/components/chatRows";
import type { ChatEvent, Message, PendingMessage } from "@/types/chat";

function msg(id: string, createdAt: string): Message {
  return {
    id,
    chat_id: "c1",
    sender_id: "u1",
    source_lang: "uk",
    original_text: id,
    style: "auto",
    reply_to_id: null,
    created_at: createdAt,
    translated_text: null,
    deleted_at: null,
  };
}

const TODAY = msg("today", "2026-07-21T16:00:00");
const YESTERDAY = msg("yesterday", "2026-07-20T18:00:00");

it("finds a message among the rows", () => {
  const rows = buildRows([], [TODAY, YESTERDAY]);
  expect(rows[indexOfMessage(rows, "yesterday")]).toMatchObject({
    kind: "message",
    data: { id: "yesterday" },
  });
});

it("counts the dividers and events that sit between messages", () => {
  const event: ChatEvent = {
    id: "e1",
    chat_id: "c1",
    actor_id: "u2",
    actor_name: "Pierre",
    kind: "member_added",
    created_at: "2026-07-21T12:00:00",
  };
  const pending: PendingMessage = {
    client_msg_id: "p1",
    text: "не надіслано",
    created_at: "2026-07-21T17:00:00",
  };
  const rows = buildRows([pending], [TODAY, YESTERDAY], [event]);

  const index = indexOfMessage(rows, "yesterday");
  expect(index).toBeGreaterThan(1);
  expect(rows[index]).toMatchObject({ kind: "message", data: { id: "yesterday" } });
});

it("returns -1 for a message outside the loaded pages, so nothing is guessed", () => {
  const rows = buildRows([], [TODAY]);
  expect(indexOfMessage(rows, "an-old-one")).toBe(-1);
});

it("never matches a pending message, which has no id to quote yet", () => {
  const rows = buildRows([{ client_msg_id: "p1", text: "x", created_at: "2026-07-21T17:00:00" }], []);
  expect(indexOfMessage(rows, "p1")).toBe(-1);
});
