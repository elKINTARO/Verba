const mockFetch = jest.fn(async (_path: string, _options?: { method?: string; auth?: boolean }) => null);
jest.mock("@/services/api", () => ({
  apiFetch: (path: string, options?: { method?: string; auth?: boolean }) =>
    mockFetch(path, options),
}));

import { blocksService } from "@/services/blocks";

beforeEach(() => mockFetch.mockClear());

it("asks for the list of people I blocked, signed in", () => {
  blocksService.list();

  expect(mockFetch).toHaveBeenCalledWith("/users/me/blocked", { auth: true });
});

it("blocks one person by id", () => {
  blocksService.block("pierre");

  expect(mockFetch).toHaveBeenCalledWith("/users/pierre/block", { method: "POST", auth: true });
});

it("unblocks one person by id", () => {
  blocksService.unblock("pierre");

  expect(mockFetch).toHaveBeenCalledWith("/users/pierre/block", { method: "DELETE", auth: true });
});
