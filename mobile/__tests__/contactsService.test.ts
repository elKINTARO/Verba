const mockFetch = jest.fn(async (_path: string, _options?: { body?: unknown }) => ({}));
jest.mock("@/services/api", () => ({
  apiFetch: (path: string, options?: { body?: unknown }) => mockFetch(path, options),
}));

import { contactsService } from "@/services/contacts";

const bodyOf = () => mockFetch.mock.calls.at(-1)?.[1]?.body;

beforeEach(() => mockFetch.mockClear());

describe("adding a contact", () => {
  it("sends the number they were found by, which is what unlocks it later", () => {
    contactsService.add("pierre", "+33612345678");

    expect(bodyOf()).toEqual({ user_id: "pierre", phone: "+33612345678" });
  });

  it("sends null for someone reached from a chat, claiming nothing", () => {
    contactsService.add("pierre", null);

    expect(bodyOf()).toEqual({ user_id: "pierre", phone: null });
  });
});
