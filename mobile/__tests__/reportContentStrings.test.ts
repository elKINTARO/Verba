import { STRINGS, UI_LANGS } from "@/i18n/strings";
import { REPORT_REASONS } from "@/services/contentReports";

it.each(REPORT_REASONS)("has a label for the reason %s", (reason) => {
  expect(STRINGS).toHaveProperty(`reason_${reason}`);
});

describe.each(UI_LANGS)("reporting, in %s", (lang) => {
  it("leaves room for the name in the block switch", () => {
    expect(STRINGS.report_content_block[lang]).toContain("{name}");
  });

  it("tells the person what a moderator will see", () => {
    expect(STRINGS.report_content_hint[lang]).toMatch(/5|الخمس/);
  });

  it("does not call a report about a message the same as one about a translation", () => {
    expect(STRINGS.action_report_content[lang]).not.toBe(STRINGS.action_report_translation[lang]);
  });
});
