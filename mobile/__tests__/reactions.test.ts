import { applyMine, myReaction, quickToggle } from "@/hooks/useReactions";
import type { Reaction } from "@/types/chat";

const ME = "me";
const OTHER = "partner";
const THUMB = "👍";
const HEART = "❤️";

describe("what the chips look like after my tap", () => {
  it("adds a group when nobody had used that emoji", () => {
    expect(applyMine([], ME, THUMB)).toEqual([{ emoji: THUMB, user_ids: [ME] }]);
  });

  it("joins the group when someone else got there first", () => {
    const before: Reaction[] = [{ emoji: THUMB, user_ids: [OTHER] }];

    expect(applyMine(before, ME, THUMB)).toEqual([{ emoji: THUMB, user_ids: [OTHER, ME] }]);
  });

  it("moves me out of the old emoji — one reaction per person", () => {
    const before: Reaction[] = [{ emoji: THUMB, user_ids: [ME] }];

    expect(applyMine(before, ME, HEART)).toEqual([{ emoji: HEART, user_ids: [ME] }]);
  });

  it("leaves the old group standing when someone else is still in it", () => {
    const before: Reaction[] = [{ emoji: THUMB, user_ids: [ME, OTHER] }];

    expect(applyMine(before, ME, HEART)).toEqual([
      { emoji: THUMB, user_ids: [OTHER] },
      { emoji: HEART, user_ids: [ME] },
    ]);
  });

  it("removes the group entirely when I was the only one in it", () => {
    const before: Reaction[] = [{ emoji: THUMB, user_ids: [ME] }];

    expect(applyMine(before, ME, null)).toEqual([]);
  });

  it("leaves other people's reactions alone when I take mine off", () => {
    const before: Reaction[] = [{ emoji: THUMB, user_ids: [ME, OTHER] }];

    expect(applyMine(before, ME, null)).toEqual([{ emoji: THUMB, user_ids: [OTHER] }]);
  });

  it("does not mutate what it was given — the cache holds that array", () => {
    const before: Reaction[] = [{ emoji: THUMB, user_ids: [OTHER] }];

    applyMine(before, ME, THUMB);

    expect(before).toEqual([{ emoji: THUMB, user_ids: [OTHER] }]);
  });

  it("copes with a message that has no reactions field at all", () => {
    expect(applyMine(undefined, ME, THUMB)).toEqual([{ emoji: THUMB, user_ids: [ME] }]);
  });
});

describe("what a double tap does", () => {
  it("adds the quick reaction when I left none", () => {
    expect(quickToggle(null)).toBe(THUMB);
  });

  it("takes mine off when it is the quick one", () => {
    expect(quickToggle(THUMB)).toBeNull();
  });

  it("takes mine off when it is some other emoji, rather than swapping it", () => {
    expect(quickToggle(HEART)).toBeNull();
  });
});

describe("which emoji is mine", () => {
  it("finds it whichever group I am in", () => {
    const groups: Reaction[] = [
      { emoji: THUMB, user_ids: [OTHER] },
      { emoji: HEART, user_ids: [ME] },
    ];

    expect(myReaction(groups, ME)).toBe(HEART);
  });

  it("is null when I reacted to nothing", () => {
    expect(myReaction([{ emoji: THUMB, user_ids: [OTHER] }], ME)).toBeNull();
  });

  it("is null before the session is known, rather than guessing", () => {
    expect(myReaction([{ emoji: THUMB, user_ids: [ME] }], undefined)).toBeNull();
  });
});
