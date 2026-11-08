import type { ChatEvent, Message, PendingMessage } from "@/types/chat";

export type ChatRow =
  | { kind: "pending"; key: string; data: PendingMessage }
  | { kind: "message"; key: string; data: Message }
  | { kind: "event"; key: string; data: ChatEvent }
  | { kind: "divider"; key: string; data: string };

export function indexOfMessage(rows: ChatRow[], messageId: string): number {
  return rows.findIndex((row) => row.kind === "message" && row.data.id === messageId);
}

export function startOfDay(iso: string): number {
  const d = new Date(iso);
  return new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
}

export function buildRows(
  pending: PendingMessage[],
  messages: Message[],
  events: ChatEvent[] = [],
): ChatRow[] {
  const seen = new Set<string>();
  const timeline: ({ at: string; id: string } & (
    | { kind: "message"; data: Message }
    | { kind: "event"; data: ChatEvent }
  ))[] = [];

  for (const m of messages) {
    if (seen.has(`m:${m.id}`)) continue;
    seen.add(`m:${m.id}`);
    timeline.push({ kind: "message", at: m.created_at, id: m.id, data: m });
  }
  for (const e of events) {
    if (seen.has(`e:${e.id}`)) continue;
    seen.add(`e:${e.id}`);
    timeline.push({ kind: "event", at: e.created_at, id: e.id, data: e });
  }

  timeline.sort((a, b) => (a.at === b.at ? (a.id < b.id ? 1 : -1) : a.at < b.at ? 1 : -1));

  const rows: ChatRow[] = pending.map((p) => ({
    kind: "pending",
    key: p.client_msg_id,
    data: p,
  }));

  timeline.forEach((item, i) => {
    rows.push(
      item.kind === "message"
        ? { kind: "message", key: item.id, data: item.data }
        : { kind: "event", key: `event-${item.id}`, data: item.data },
    );
    const older = timeline[i + 1];
    const startsDay = !older || startOfDay(item.at) !== startOfDay(older.at);
    if (startsDay) {
      rows.push({ kind: "divider", key: `divider-${item.at}-${item.id}`, data: item.at });
    }
  });

  return rows;
}
