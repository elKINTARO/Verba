import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react-native";
import React from "react";

import { applyPresenceFrame, forgetPresence, useIsOnline } from "@/hooks/usePresence";

const OTHER = "user-other";

let queryClient: QueryClient;

beforeEach(() => {
  queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
});

afterEach(() => {
  queryClient.clear();
  queryClient.unmount();
});

async function renderIsOnline(userId: string | undefined) {
  return renderHook(() => useIsOnline(userId), {
    wrapper: ({ children }: { children: React.ReactNode }) => (
      <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
    ),
  });
}

it("a snapshot turns its users online, everyone else stays offline", async () => {
  applyPresenceFrame(queryClient, { type: "presence.snapshot", payload: { online: [OTHER] } });

  expect((await renderIsOnline(OTHER)).result.current).toBe(true);
  expect((await renderIsOnline("someone-else")).result.current).toBe(false);
  expect((await renderIsOnline(undefined)).result.current).toBe(false);
});

it("an update flips one user without touching the rest", async () => {
  applyPresenceFrame(queryClient, {
    type: "presence.snapshot",
    payload: { online: [OTHER, "second"] },
  });
  applyPresenceFrame(queryClient, {
    type: "presence.update",
    payload: { user_id: OTHER, status: "offline" },
  });

  expect((await renderIsOnline(OTHER)).result.current).toBe(false);
  expect((await renderIsOnline("second")).result.current).toBe(true);
});

it("a fresh snapshot replaces the map — absence means offline", async () => {
  applyPresenceFrame(queryClient, { type: "presence.snapshot", payload: { online: [OTHER] } });
  applyPresenceFrame(queryClient, { type: "presence.snapshot", payload: { online: ["second"] } });

  expect((await renderIsOnline(OTHER)).result.current).toBe(false);
  expect((await renderIsOnline("second")).result.current).toBe(true);
});

it("reports non-presence frames as unhandled", () => {
  expect(
    applyPresenceFrame(queryClient, { type: "message.new", payload: {} }),
  ).toBe(false);
});

it("re-renders the dot when a presence frame lands after mount", async () => {
  const { result } = await renderIsOnline(OTHER);
  expect(result.current).toBe(false);

  applyPresenceFrame(queryClient, {
    type: "presence.update",
    payload: { user_id: OTHER, status: "online" },
  });
  await waitFor(() => expect(result.current).toBe(true));
});

describe("losing our own connection", () => {
  it("greys everyone out — a green dot we cannot verify is a lie", async () => {
    applyPresenceFrame(queryClient, {
      type: "presence.snapshot",
      payload: { online: [OTHER, "second"] },
    });
    const { result } = await renderIsOnline(OTHER);
    expect(result.current).toBe(true);

    forgetPresence(queryClient);

    await waitFor(() => expect(result.current).toBe(false));
    expect((await renderIsOnline("second")).result.current).toBe(false);
  });

  it("goes green again from the snapshot the server sends on reconnect", async () => {
    applyPresenceFrame(queryClient, { type: "presence.snapshot", payload: { online: [OTHER] } });
    forgetPresence(queryClient);

    applyPresenceFrame(queryClient, { type: "presence.snapshot", payload: { online: [OTHER] } });

    expect((await renderIsOnline(OTHER)).result.current).toBe(true);
  });
});
