import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react-native";
import React from "react";

import { SystemEvent } from "@/components/SystemEvent";
import type { ChatEvent } from "@/types/chat";

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: { id: "me", display_name: "Me", reading_language: "uk" } }),
}));

const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });

const BASE: ChatEvent = {
  id: "e1",
  chat_id: "c1",
  actor_id: "olena",
  actor_name: "Олена",
  target_id: "pierre",
  target_name: "П'єр",
  kind: "member_added",
  created_at: "2026-08-07T10:00:00.000Z",
};

const show = (event: Partial<ChatEvent>) =>
  render(
    <QueryClientProvider client={client}>
      <SystemEvent event={{ ...BASE, ...event } as ChatEvent} />
    </QueryClientProvider>,
  );

describe("the line a group leaves behind", () => {
  it("names who added whom", async () => {
    const view = await show({ kind: "member_added" });

    expect(view.queryByText(/Олена/)).not.toBeNull();
    expect(view.queryByText(/П'єр/)).not.toBeNull();
    expect(view.queryByTestId("system-event-member_added")).not.toBeNull();
  });

  it("says removed, not added, when someone was taken out", async () => {
    const view = await show({ kind: "member_removed" });

    expect(view.queryByText(/вилучив/)).not.toBeNull();
    expect(view.queryByText(/додав/)).toBeNull();
  });

  it("says left rather than naming a second person, because there is not one", async () => {
    const view = await show({ kind: "member_left", target_id: "olena", target_name: "Олена" });

    expect(view.queryByText(/вийшов/)).not.toBeNull();
    expect(view.queryByText(/П'єр/)).toBeNull();
  });

  it("says what the group was renamed to, not just that it was renamed", async () => {
    const view = await show({
      kind: "group_renamed",
      title: "Реліз",
      target_id: null,
      target_name: null,
    });

    expect(view.queryByTestId("system-event-group_renamed")).not.toBeNull();
    expect(view.queryByText(/Олена/)).not.toBeNull();
    expect(view.queryByText(/Реліз/)).not.toBeNull();
  });

  it("leaves no stray placeholder on a rename, which has nobody on the other end", async () => {
    const view = await show({
      kind: "group_renamed",
      title: "Реліз",
      target_id: null,
      target_name: null,
    });

    expect(view.queryByText(/\{title\}|\{name\}|\{actor\}/)).toBeNull();
    expect(view.queryByText(/П'єр/)).toBeNull();
  });

  it("names a departed account rather than printing nothing", async () => {
    const view = await show({ kind: "member_removed", target_name: null });

    expect(view.queryByText(/Олена/)).not.toBeNull();
    expect(view.queryByText(/undefined|null/)).toBeNull();
  });

  it("gives each kind its own icon, so the pills are not four identical greys", async () => {
    const added = await show({ kind: "member_added" });
    const left = await show({ kind: "member_left" });

    expect(added.queryByTestId("icon-person-add-outline")).not.toBeNull();
    expect(left.queryByTestId("icon-exit-outline")).not.toBeNull();
  });
});
