import { fireEvent, render } from "@testing-library/react-native";
import React from "react";
import { Linking } from "react-native";

import { linkParts } from "@/components/Linkified";
import { MessageBubble } from "@/components/MessageBubble";

jest.mock("@/i18n/useT", () => ({
  useT: () => (key: string) => key,
  useUiLang: () => "uk",
}));

const AT = "2026-07-21T14:28:00.000Z";

describe("finding links in a message", () => {
  it("leaves plain text as one piece", () => {
    expect(linkParts("Зустрінемось о 15:00")).toEqual([{ text: "Зустрінемось о 15:00" }]);
  });

  it("cuts a link out of the sentence around it", () => {
    expect(linkParts("Звіт тут https://docs.example.com/q3?x=1 до п'ятниці")).toEqual([
      { text: "Звіт тут " },
      { text: "https://docs.example.com/q3?x=1", url: "https://docs.example.com/q3?x=1" },
      { text: " до п'ятниці" },
    ]);
  });

  it("leaves the full stop at the end of a sentence out of the link", () => {
    expect(linkParts("Дивись https://verba.app.")).toEqual([
      { text: "Дивись " },
      { text: "https://verba.app", url: "https://verba.app" },
      { text: "." },
    ]);
  });

  it("opens a www address over https", () => {
    expect(linkParts("www.example.com")).toEqual([
      { text: "www.example.com", url: "https://www.example.com" },
    ]);
  });

  it("never makes a link of anything that is not a web address", () => {
    for (const text of ["javascript:alert(1)", "звіт.pdf", "ціна 1.5 грн", "https://"]) {
      expect(linkParts(text).every((part) => !part.url)).toBe(true);
    }
  });
});

it("opens a link in a message when it is tapped", async () => {
  const open = jest.spyOn(Linking, "openURL").mockResolvedValue(true);
  const view = await render(
    <MessageBubble text="Звіт: https://docs.example.com/q3" createdAt={AT} own={false} />,
  );

  await fireEvent.press(view.getByTestId("message-link"));

  expect(open).toHaveBeenCalledWith("https://docs.example.com/q3");
  open.mockRestore();
});
