import { emptyKey, selectChats, sortChats } from "@/hooks/useChats";
import type { Chat } from "@/types/chat";

function chat(
  id: string,
  opts: {
    pinned?: boolean;
    archived?: boolean;
    unread?: number;
    last?: string;
    created?: string;
    group?: boolean;
  } = {},
): Chat {
  return {
    id,
    type: opts.group ? "group" : "direct",
    title: null,
    participants: [],
    realtime_translation_enabled: true,
    last_message: opts.last
      ? { id: `m-${id}`, sender_id: "u", original_text: "x", created_at: opts.last, deleted_at: null }
      : null,
    unread_count: opts.unread ?? 0,
    style_preference: "auto",
    pinned: opts.pinned ?? false,
    archived: opts.archived ?? false,
    created_at: opts.created ?? "2026-01-01T00:00:00Z",
  };
}

const OLD = "2026-01-01T09:00:00Z";
const MID = "2026-03-01T09:00:00Z";
const NEW = "2026-06-01T09:00:00Z";

it("puts pinned chats above unpinned ones regardless of activity", () => {
  const rows = sortChats([
    chat("active", { last: NEW }),
    chat("pinned-stale", { pinned: true, last: OLD }),
  ]);
  expect(rows.map((c) => c.id)).toEqual(["pinned-stale", "active"]);
});

it("orders within each group by most recent activity", () => {
  const rows = sortChats([
    chat("a", { last: OLD }),
    chat("b", { last: NEW }),
    chat("c", { last: MID }),
  ]);
  expect(rows.map((c) => c.id)).toEqual(["b", "c", "a"]);
});

it("orders pinned chats among themselves by activity too", () => {
  const rows = sortChats([
    chat("p-old", { pinned: true, last: OLD }),
    chat("p-new", { pinned: true, last: NEW }),
    chat("loose", { last: MID }),
  ]);
  expect(rows.map((c) => c.id)).toEqual(["p-new", "p-old", "loose"]);
});

it("falls back to created_at for a chat with no messages", () => {
  const rows = sortChats([
    chat("has-msg", { last: OLD }),
    chat("empty-new", { created: NEW }),
  ]);
  expect(rows.map((c) => c.id)).toEqual(["empty-new", "has-msg"]);
});

it("does not mutate the input array", () => {
  const input = [chat("a", { last: OLD }), chat("b", { last: NEW })];
  const before = input.map((c) => c.id);
  sortChats(input);
  expect(input.map((c) => c.id)).toEqual(before);
});

describe("selectChats — tabs", () => {
  const chats = [
    chat("plain", { last: NEW }),
    chat("unread", { last: MID, unread: 3 }),
    chat("archived", { last: OLD, archived: true }),
    chat("archived-unread", { last: NEW, archived: true, unread: 5 }),
  ];

  it("'all' shows non-archived chats only", () => {
    expect(selectChats(chats, "all").map((c) => c.id)).toEqual(["plain", "unread"]);
  });

  it("'unread' shows non-archived unread chats only", () => {
    expect(selectChats(chats, "unread").map((c) => c.id)).toEqual(["unread"]);
  });

  it("'archived' shows archived chats only", () => {
    expect(new Set(selectChats(chats, "archived").map((c) => c.id))).toEqual(
      new Set(["archived", "archived-unread"]),
    );
  });

  it("keeps pinned-first ordering inside the archive tab", () => {
    const withPin = [
      chat("a-stale", { last: OLD, archived: true }),
      chat("a-pinned", { last: "2025-01-01T00:00:00Z", archived: true, pinned: true }),
    ];
    expect(selectChats(withPin, "archived").map((c) => c.id)).toEqual(["a-pinned", "a-stale"]);
  });
});

describe("the Groups tab", () => {
  it("shows only group chats", () => {
    const rows = selectChats(
      [chat("direct-1"), chat("group-1", { group: true }), chat("direct-2")],
      "groups",
    );

    expect(rows.map((c) => c.id)).toEqual(["group-1"]);
  });

  it("does not drag an archived group back into view", () => {
    const rows = selectChats(
      [chat("live", { group: true }), chat("put-away", { group: true, archived: true })],
      "groups",
    );

    expect(rows.map((c) => c.id)).toEqual(["live"]);
  });

  it("keeps groups in the other tabs too — it is a filter, not a home", () => {
    const chats = [chat("direct-1"), chat("group-1", { group: true, unread: 3 })];

    expect(selectChats(chats, "all").map((c) => c.id)).toEqual(["direct-1", "group-1"]);
    expect(selectChats(chats, "unread").map((c) => c.id)).toEqual(["group-1"]);
  });

  it("sorts groups the same way as everything else", () => {
    const rows = selectChats(
      [
        chat("stale", { group: true, last: OLD }),
        chat("pinned", { group: true, pinned: true, last: OLD }),
        chat("fresh", { group: true, last: NEW }),
      ],
      "groups",
    );

    expect(rows.map((c) => c.id)).toEqual(["pinned", "fresh", "stale"]);
  });
});

describe("what an empty tab says", () => {
  it("names the tab you are looking at, not chats in general", () => {
    expect(emptyKey("all", false)).toBe("no_chats");
    expect(emptyKey("unread", false)).toBe("no_unread");
    expect(emptyKey("groups", false)).toBe("no_groups");
    expect(emptyKey("archived", false)).toBe("no_archived");
  });

  it("says the load failed instead, whichever tab that happened on", () => {
    for (const filter of ["all", "unread", "groups", "archived"] as const) {
      expect(emptyKey(filter, true)).toBe("error_load_chats");
    }
  });

  it("gives every tab its own words — none may share", () => {
    const keys = (["all", "unread", "groups", "archived"] as const).map((f) => emptyKey(f, false));

    expect(new Set(keys).size).toBe(keys.length);
  });
});
