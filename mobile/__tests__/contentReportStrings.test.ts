import { STRINGS, UI_LANGS } from "@/i18n/strings";

describe.each(UI_LANGS)("moderation, in %s", (lang) => {
  it("leaves room for the name in the ban question", () => {
    expect(STRINGS.content_report_ban_confirm[lang]).toContain("{name}");
  });

  it("leaves room for the address on the blocked-account screen", () => {
    expect(STRINGS.banned_contact[lang]).toContain("{email}");
  });

  it("tells the three decisions apart", () => {
    const labels = [
      STRINGS.content_status_dismissed[lang],
      STRINGS.content_status_removed[lang],
      STRINGS.content_status_banned[lang],
    ];
    expect(new Set(labels).size).toBe(3);
  });
});
