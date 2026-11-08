import { render } from "@testing-library/react-native";
import React from "react";

import { ApiError } from "@/services/api";
import type { AdminPerson } from "@/types/admin";

const person = (over: Partial<AdminPerson> = {}): AdminPerson => ({
  phone: "+380501112233",
  note: null,
  has_access: true,
  has_account: true,
  user_id: "u1",
  display_name: "Оля",
  is_admin: false,
  ...over,
});

const ME = { id: "me", phone: "+380500000000" };

let mockPeople: { data?: AdminPerson[]; isLoading: boolean; error: unknown } = {
  data: [],
  isLoading: false,
  error: null,
};
const failed = (error: unknown, submittedAt = 1) => ({ error, submittedAt });
const succeeded = (submittedAt: number) => ({ error: null, submittedAt });
const untouched = { error: null, submittedAt: 0 };

let mockAllow: { error: unknown; submittedAt: number; isPending?: boolean } = untouched;
let mockDisallow: { error: unknown; submittedAt: number; isPending?: boolean } = untouched;
let mockSetAdmin: { error: unknown; submittedAt: number; isPending?: boolean } = untouched;
let mockMe: unknown = { id: "me", phone: "+380500000000", reading_language: "uk", is_admin: true, manages_people: true };

jest.mock("expo-router", () => ({
  useRouter: () => ({ push: jest.fn(), replace: jest.fn(), canGoBack: () => true }),
  Redirect: ({ href }: { href: string }) =>
    require("react").createElement(
      require("react-native").Text,
      { testID: "redirect" },
      String(href),
    ),
}));

jest.mock("@/hooks/useAdmin", () => ({
  useAdminPeople: () => mockPeople,
  useAllowPhone: () => ({ mutate: jest.fn(), isPending: false, ...mockAllow }),
  useDisallowPhone: () => ({ mutate: jest.fn(), isPending: false, ...mockDisallow }),
  useSetAdmin: () => ({ mutate: jest.fn(), isPending: false, ...mockSetAdmin }),
}));

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: mockMe }),
}));

import AdminPeopleScreen, {
  emptyMessage,
  personHaystack,
  personSubtitle,
  personTitle,
  rowActions,
} from "@/app/admin/people";
import { STRINGS, type TKey } from "@/i18n/strings";

const uk = (key: TKey) => STRINGS[key].uk;

beforeEach(() => {
  mockPeople = { data: [], isLoading: false, error: null };
  mockAllow = untouched;
  mockDisallow = untouched;
  mockSetAdmin = untouched;
  mockMe = { id: "me", phone: "+380500000000", reading_language: "uk", is_admin: true, manages_people: true };
});

describe("a refusal from the server", () => {
  it("is shown when taking access away failed", async () => {
    mockDisallow = failed(new ApiError(500, "server_error", "boom"));

    const view = await render(<AdminPeopleScreen />);

    expect(view.getByTestId("admin-error")).toBeTruthy();
  });

  it("is shown when appointing failed, in words that say what to do instead", async () => {
    mockSetAdmin = failed(new ApiError(409, "last_admin", "nope"));

    const view = await render(<AdminPeopleScreen />);

    expect(view.getByTestId("admin-error")).toHaveTextContent(STRINGS.error_last_admin.uk);
  });

  it("is shown when adding a number failed", async () => {
    mockAllow = failed(new ApiError(400, "bad_request", "boom"));

    const view = await render(<AdminPeopleScreen />);

    expect(view.getByTestId("admin-error")).toBeTruthy();
  });

  it("speaks for the last thing tried, not for the first that ever failed", async () => {
    mockAllow = failed(new ApiError(409, "access_required", "earlier"), 1);
    mockSetAdmin = failed(new ApiError(409, "last_admin", "just now"), 2);

    const view = await render(<AdminPeopleScreen />);

    expect(view.getByTestId("admin-error")).toHaveTextContent(STRINGS.error_last_admin.uk);
    expect(view.queryByText(STRINGS.error_access_required.uk)).toBeNull();
  });

  it("goes quiet once a later action has gone through", async () => {
    mockDisallow = failed(new ApiError(500, "server_error", "boom"), 1);
    mockAllow = succeeded(2);

    const view = await render(<AdminPeopleScreen />);

    expect(view.queryByTestId("admin-error")).toBeNull();
  });

  it("still says the list is broken after an action has gone through", async () => {
    mockPeople = { data: undefined, isLoading: false, error: new ApiError(500, "e", "boom") };
    mockAllow = succeeded(2);

    const view = await render(<AdminPeopleScreen />);

    expect(view.getByTestId("admin-error")).toBeTruthy();
  });

  it("is shown when the list itself could not be loaded", async () => {
    mockPeople = { data: undefined, isLoading: false, error: new ApiError(500, "e", "boom") };

    const view = await render(<AdminPeopleScreen />);

    expect(view.getByTestId("admin-error")).toBeTruthy();
  });

  it("stays quiet when nothing failed", async () => {
    const view = await render(<AdminPeopleScreen />);

    expect(view.queryByTestId("admin-error")).toBeNull();
  });
});

describe("what a row may be asked to do", () => {
  const keys = (p: AdminPerson) => rowActions(p, ME).map((a) => a.key);

  it("offers both for an ordinary colleague", () => {
    expect(keys(person())).toEqual(["admin", "revoke"]);
  });

  it("offers nothing on your own row", () => {
    expect(keys(person({ user_id: ME.id, phone: ME.phone }))).toEqual([]);
  });

  it("offers no appointment for a number nobody has signed in on", () => {
    expect(keys(person({ user_id: null, has_account: false, display_name: null }))).toEqual([
      "revoke",
    ]);
  });

  it("giving access back is not destructive — it asks no question", () => {
    expect(rowActions(person({ has_access: false }), ME)[0].destructive).toBeUndefined();
  });

  it("offers to give access back instead of taking it away", () => {
    expect(keys(person({ has_access: false }))).toEqual(["restore"]);
  });

  it("does not offer to appoint somebody who cannot sign in", () => {
    expect(keys(person({ has_access: false }))).not.toContain("admin");
  });

  it("still offers to clear a flag that is already stale", () => {
    expect(rowActions(person({ has_access: false, is_admin: true }), ME)).toEqual([
      { key: "admin", labelKey: "admin_dismiss_admin" },
      { key: "restore", labelKey: "admin_restore_access" },
    ]);
  });

  it("offers nothing at all while it does not yet know whose screen this is", () => {
    expect(rowActions(person(), undefined)).toEqual([]);
    expect(rowActions(person({ is_admin: true }), null)).toEqual([]);
  });

  it("names the opposite of what somebody already is", () => {
    expect(rowActions(person({ is_admin: true }), ME)[0].labelKey).toBe("admin_dismiss_admin");
    expect(rowActions(person({ is_admin: false }), ME)[0].labelKey).toBe("admin_make_admin");
  });

  it("marks taking access away as the destructive one", () => {
    expect(rowActions(person(), ME).find((a) => a.key === "revoke")?.destructive).toBe(true);
  });
});

describe("reading the list", () => {
  it("calls a number nobody has used by its number, not by an empty name", () => {
    expect(personTitle(person({ display_name: null, user_id: null }))).toBe("+380501112233");
    expect(personTitle(person({ display_name: "  " }))).toBe("+380501112233");
  });

  it("keeps the number in sight for somebody who also has a note", () => {
    const line = personSubtitle(person({ note: "Іван, бухгалтерія" }), uk);

    expect(line).toBe("+380501112233 · Іван, бухгалтерія");
  });

  it("does not print the number twice when it is already the title", () => {
    const invited = person({ display_name: null, user_id: null, has_account: false });

    expect(personTitle(invited)).toBe("+380501112233");
    expect(personSubtitle(invited, uk)).toBe(STRINGS.admin_never_signed_in.uk);
  });

  it("still says nobody has used a number that carries a note", () => {
    const invited = person({
      display_name: null,
      user_id: null,
      has_account: false,
      note: "Іван",
    });

    expect(personSubtitle(invited, uk)).toBe(`Іван · ${STRINGS.admin_never_signed_in.uk}`);
  });

  it("shows the number under the name on the screen itself", async () => {
    mockPeople = {
      data: [person({ note: "Іван, бухгалтерія" })],
      isLoading: false,
      error: null,
    };

    const view = await render(<AdminPeopleScreen />);

    expect(view.queryByText(/\+380501112233/)).toBeTruthy();
  });

  it("searches the note as well as the name and the number", () => {
    const haystack = personHaystack(person({ note: "Іван, бухгалтерія" }));

    expect(haystack).toContain("бухгалтерія");
    expect(haystack).toContain("+380501112233");
    expect(haystack).toContain("оля");
  });

  it("shows who has no access, so a leaver is not mistaken for a colleague", async () => {
    mockPeople = { data: [person({ has_access: false })], isLoading: false, error: null };

    const view = await render(<AdminPeopleScreen />);

    expect(view.queryByText(STRINGS.admin_no_access.uk)).toBeTruthy();
  });

  it("marks the administrators", async () => {
    mockPeople = { data: [person({ is_admin: true })], isLoading: false, error: null };

    const view = await render(<AdminPeopleScreen />);

    expect(view.queryByText(STRINGS.admin_badge.uk)).toBeTruthy();
  });

  it("says nothing was found rather than that nobody is here", () => {
    expect(emptyMessage("Іван")).toBe("search_nothing_found");
    expect(emptyMessage("   ")).toBe("admin_empty");
    expect(emptyMessage("")).toBe("admin_empty");
  });

  it("says the list is empty when it truly is", async () => {
    const view = await render(<AdminPeopleScreen />);

    expect(view.queryByText(STRINGS.admin_empty.uk)).toBeTruthy();
  });
});

describe("while something is under way", () => {
  it("says so, so the same row is not tapped twice", async () => {
    mockDisallow = { ...untouched, isPending: true };
    mockPeople = { data: [person()], isLoading: false, error: null };

    const view = await render(<AdminPeopleScreen />);

    expect(view.queryByTestId("admin-busy")).toBeTruthy();
    expect(view.getByTestId("admin-row-+380501112233")).toBeDisabled();
  });

  it("leaves the rows alone when nothing is happening", async () => {
    mockPeople = { data: [person()], isLoading: false, error: null };

    const view = await render(<AdminPeopleScreen />);

    expect(view.queryByTestId("admin-busy")).toBeNull();
    expect(view.getByTestId("admin-row-+380501112233")).toBeEnabled();
  });
});

describe("somebody who is not an administrator", () => {
  it("is sent back instead of being shown a panel that refuses everything", async () => {
    mockMe = { id: "u2", phone: "+380509998877", reading_language: "uk", is_admin: false };

    const view = await render(<AdminPeopleScreen />);

    expect(view.queryByTestId("redirect")).toHaveTextContent("/(app)/settings");
    expect(view.queryByTestId("admin-search")).toBeNull();
  });

  it("is sent back too when sign-up is open and the list of numbers is closed", async () => {
    mockMe = { id: "me", phone: "+380500000000", reading_language: "uk", is_admin: true, manages_people: false };

    const view = await render(<AdminPeopleScreen />);

    expect(view.queryByTestId("redirect")).toHaveTextContent("/(app)/settings");
  });

  it("is not sent anywhere while the session is still unknown", async () => {
    mockMe = undefined;

    const view = await render(<AdminPeopleScreen />);

    expect(view.queryByTestId("redirect")).toBeNull();
  });
});
