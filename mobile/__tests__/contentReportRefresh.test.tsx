import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react-native";
import React from "react";

const mockAct = jest.fn(async () => null);
jest.mock("@/services/admin", () => ({
  adminService: { actOnContentReport: (...a: unknown[]) => mockAct(...(a as [])) },
}));

import { ADMIN_CONTENT_REPORTS_KEY, ADMIN_PEOPLE_KEY, useActOnContentReport } from "@/hooks/useAdmin";

it("refreshes the queue and the list of people after a ban, so neither shows the old state", async () => {
  const client = new QueryClient();
  client.setQueryData([...ADMIN_CONTENT_REPORTS_KEY, "new"], []);
  client.setQueryData(ADMIN_PEOPLE_KEY, []);
  const wrapper = ({ children }: { children: React.ReactNode }) => (
    <QueryClientProvider client={client}>{children}</QueryClientProvider>
  );
  const { result } = await renderHook(() => useActOnContentReport(), { wrapper });

  await act(async () => result.current.mutate({ reportId: "r1", action: "ban" }));

  await waitFor(() => {
    expect(client.getQueryState([...ADMIN_CONTENT_REPORTS_KEY, "new"])?.isInvalidated).toBe(true);
    expect(client.getQueryState(ADMIN_PEOPLE_KEY)?.isInvalidated).toBe(true);
  });
});

it("refreshes even when the action was refused, because that usually means the queue is stale", async () => {
  mockAct.mockRejectedValueOnce(new Error("409"));
  const client = new QueryClient();
  client.setQueryData([...ADMIN_CONTENT_REPORTS_KEY, "new"], []);
  const wrapper = ({ children }: { children: React.ReactNode }) => (
    <QueryClientProvider client={client}>{children}</QueryClientProvider>
  );
  const { result } = await renderHook(() => useActOnContentReport(), { wrapper });

  await act(async () => result.current.mutate({ reportId: "r1", action: "dismiss" }));

  await waitFor(() =>
    expect(client.getQueryState([...ADMIN_CONTENT_REPORTS_KEY, "new"])?.isInvalidated).toBe(true),
  );
});
