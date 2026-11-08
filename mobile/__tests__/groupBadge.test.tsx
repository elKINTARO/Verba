import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react-native";
import React from "react";

import { Avatar } from "@/components/Avatar";
import { ChatListRow } from "@/components/ChatListRow";
import type { Chat } from "@/types/chat";

function chat(type: "direct" | "group"): Chat {
  return {
    id: "c1",
    type,
    title: type === "group" ? "Реліз" : null,
    participants: [],
    realtime_translation_enabled: true,
    last_message: null,
    unread_count: 0,
    style_preference: "auto",
    pinned: false,
    archived: false,
    created_at: "2026-08-01T10:00:00Z",
  };
}

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: { id: "me", display_name: "Me", reading_language: "uk" } }),
}));

const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });

const row = (type: "direct" | "group") =>
  render(
    <QueryClientProvider client={client}>
      <ChatListRow chat={chat(type)} title="Реліз" onPress={() => {}} />
    </QueryClientProvider>,
  );

describe("telling a group apart in the list", () => {
  it("marks a group row", async () => {
    const view = await row("group");

    expect(view.queryByTestId("group-badge")).not.toBeNull();
  });

  it("leaves a two-person row unmarked — otherwise the mark says nothing", async () => {
    const view = await row("direct");

    expect(view.queryByTestId("group-badge")).toBeNull();
  });

  it("still shows the initials underneath, so the row reads the same otherwise", async () => {
    const view = await row("group");

    expect(view.queryByText("Р")).not.toBeNull();
  });

  it("puts the mark on the avatar rather than in the flow of the row", async () => {
    const view = await render(<Avatar name="Реліз" group />);

    const badge = view.getByTestId("group-badge");
    const style = Array.isArray(badge.props.style)
      ? Object.assign({}, ...badge.props.style.flat())
      : badge.props.style;
    expect(style.position).toBe("absolute");
  });

  it("scales the mark with the avatar, so a big avatar does not get a speck", async () => {
    const small = await render(<Avatar name="Реліз" size={40} group />);
    const large = await render(<Avatar name="Реліз" size={96} group />);

    const width = (view: Awaited<ReturnType<typeof render>>) => {
      const badge = view.getByTestId("group-badge");
      const style = Array.isArray(badge.props.style)
        ? Object.assign({}, ...badge.props.style.flat())
        : badge.props.style;
      return style.width;
    };

    expect(width(large)).toBeGreaterThan(width(small));
  });

  it("keeps the mark round at every size", async () => {
    const view = await render(<Avatar name="Реліз" size={96} group />);

    const badge = view.getByTestId("group-badge");
    const style = Array.isArray(badge.props.style)
      ? Object.assign({}, ...badge.props.style.flat())
      : badge.props.style;
    expect(style.borderRadius).toBe(style.width / 2);
  });
});
