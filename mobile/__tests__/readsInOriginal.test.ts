import { readsInOriginal } from "@/services/readsInOriginal";

const me = { reading_language: "uk", understood_languages: ["pl", "en"] };

it("reads the reading language as written", () => {
  expect(readsInOriginal(me, "uk")).toBe(true);
});

it("reads a language from the list as written", () => {
  expect(readsInOriginal(me, "pl")).toBe(true);
});

it("needs a translation for any other language", () => {
  expect(readsInOriginal(me, "fr")).toBe(false);
});

it("needs a translation for everything but the reading language when the list is empty", () => {
  expect(readsInOriginal({ ...me, understood_languages: [] }, "pl")).toBe(false);
});

it("needs a translation for everything when the session is not known yet", () => {
  expect(readsInOriginal(undefined, "uk")).toBe(false);
});

it("copes with a session that has no list at all", () => {
  expect(readsInOriginal({ reading_language: "uk" } as typeof me, "pl")).toBe(false);
});
