import { buildRows, startOfDay } from "@/components/chatRows";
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

const TODAY_LATE = msg("today-late", "2026-07-21T16:08:00");
const TODAY_EARLY = msg("today-early", "2026-07-21T09:15:00");
const YESTERDAY = msg("yesterday", "2026-07-20T18:40:00");

it("puts the divider ABOVE the first message of a day", () => {
  const rows = buildRows([], [TODAY_LATE, TODAY_EARLY, YESTERDAY]);
  const shape = rows.map((r) =>
    r.kind === "divider" ? `divider:${startOfDay(r.data)}` : `${r.kind}:${r.key}`,
  );

  expect(shape).toEqual([
    "message:today-late",
    "message:today-early",
    `divider:${startOfDay(TODAY_EARLY.created_at)}`,
    "message:yesterday",
    `divider:${startOfDay(YESTERDAY.created_at)}`,
  ]);
});

it("emits exactly one divider per day, not one per message", () => {
  const rows = buildRows([], [TODAY_LATE, TODAY_EARLY, YESTERDAY]);
  expect(rows.filter((r) => r.kind === "divider")).toHaveLength(2);
});

it("always closes the oldest loaded day with a divider", () => {
  const rows = buildRows([], [TODAY_LATE]);
  expect(rows[rows.length - 1]).toMatchObject({ kind: "divider" });
});

it("keeps unsent messages at the very bottom, below every divider", () => {
  const pending: PendingMessage[] = [
    { client_msg_id: "p1", text: "щойно набране", created_at: "2026-07-21T16:09:00" },
  ];
  const rows = buildRows(pending, [TODAY_LATE, YESTERDAY]);

  expect(rows[0]).toMatchObject({ kind: "pending", key: "p1" });
});

it("handles an empty conversation without inventing a divider", () => {
  expect(buildRows([], [])).toEqual([]);
});

it("gives every row a unique key", () => {
  const rows = buildRows([], [TODAY_LATE, TODAY_EARLY, YESTERDAY]);
  const keys = rows.map((r) => r.key);
  expect(new Set(keys).size).toBe(keys.length);
});

describe("startOfDay", () => {
  it("groups two times on the same calendar day together", () => {
    expect(startOfDay("2026-07-21T00:01:00")).toBe(startOfDay("2026-07-21T23:59:00"));
  });

  it("separates adjacent days", () => {
    expect(startOfDay("2026-07-21T00:01:00")).not.toBe(startOfDay("2026-07-20T23:59:00"));
  });
});


function event(id: string, createdAt: string): ChatEvent {
  return {
    id,
    chat_id: "c1",
    actor_id: "u2",
    actor_name: "Anton",
    kind: "member_added",
    created_at: createdAt,
  };
}

describe("system events", () => {
  it("interleaves an event between the messages it happened between", () => {
    const ev = event("e1", "2026-07-21T12:00:00");
    const rows = buildRows([], [TODAY_LATE, TODAY_EARLY], [ev]);
    const seq = rows.filter((r) => r.kind !== "divider").map((r) => r.key);

    expect(seq).toEqual(["today-late", "event-e1", "today-early"]);
  });

  it("keeps the day divider correct with an event as the day's first row", () => {
    const ev = event("e1", "2026-07-21T06:00:00");
    const rows = buildRows([], [TODAY_LATE], [ev]);
    const last = rows[rows.length - 1];
    expect(last).toMatchObject({ kind: "divider" });
    expect(startOfDay((last as { data: string }).data)).toBe(startOfDay(ev.created_at));
  });

  it("dedupes an event that arrives from both history and the socket", () => {
    const ev = event("e1", "2026-07-21T12:00:00");
    const rows = buildRows([], [TODAY_LATE], [ev, { ...ev }]);
    expect(rows.filter((r) => r.kind === "event")).toHaveLength(1);
  });

  it("shows a lone event in an otherwise empty conversation", () => {
    const ev = event("e1", "2026-07-21T12:00:00");
    const rows = buildRows([], [], [ev]);
    expect(rows.map((r) => r.kind)).toEqual(["event", "divider"]);
  });

  it("gives every row a unique key even with events present", () => {
    const rows = buildRows(
      [],
      [TODAY_LATE, TODAY_EARLY, YESTERDAY],
      [event("e1", "2026-07-21T12:00:00"), event("e2", "2026-07-20T20:00:00")],
    );
    const keys = rows.map((r) => r.key);
    expect(new Set(keys).size).toBe(keys.length);
  });
});
