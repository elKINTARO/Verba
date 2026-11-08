import { STRINGS, UI_LANGS } from "@/i18n/strings";

describe.each(UI_LANGS)("blocking, in %s", (lang) => {
  it("leaves room for the name in the question and in the bar", () => {
    expect(STRINGS.block_confirm[lang]).toContain("{name}");
    expect(STRINGS.blocked_bar[lang]).toContain("{name}");
  });

  it("says block and unblock differently", () => {
    expect(STRINGS.action_block[lang]).not.toBe(STRINGS.action_unblock[lang]);
  });
});
