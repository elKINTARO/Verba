import { render } from "@testing-library/react-native";
import React from "react";

import { ChatHeader } from "@/components/ChatHeader";

jest.mock("expo-router", () => ({
  useRouter: () => ({ back: jest.fn(), replace: jest.fn(), canGoBack: () => true }),
}));
jest.mock("@/i18n/useT", () => ({
  useT: () => (key: string) => (key === "typing" ? "друкує…" : key),
  useUiLang: () => "uk",
}));

const base = { title: "Anton" };

it("shows the typing line while the partner types", async () => {
  const view = await render(<ChatHeader {...base} typing="друкує…" />);
  expect(view.getByText("друкує…")).toBeTruthy();
});

it("typing takes the subtitle slot over the translated-from line", async () => {
  const view = await render(<ChatHeader {...base} typing="друкує…" translatedFrom="uk" />);
  expect(view.getByText("друкує…")).toBeTruthy();
  expect(view.queryByText(/translation_label/)).toBeNull();
});

it("falls back to the translation pair when nobody is typing", async () => {
  const view = await render(<ChatHeader {...base} translatedFrom="fr" readingLanguage="uk" />);
  expect(view.queryByText("друкує…")).toBeNull();
  expect(view.getByTestId("translation-pair")).toBeTruthy();
  expect(view.getByText("FR → UK")).toBeTruthy();
});

it("offers the chevron only when the name opens something", async () => {
  const closed = await render(<ChatHeader {...base} />);
  expect(closed.queryByTestId("svg-icon-chevron-down")).toBeNull();
  const open = await render(<ChatHeader {...base} onOpenProfile={() => {}} />);
  expect(open.getByTestId("svg-icon-chevron-down")).toBeTruthy();
});

it("rings the avatar and lights its dot when the partner is online", async () => {
  const view = await render(<ChatHeader {...base} online />);
  expect(view.getByTestId("avatar-presence")).toBeTruthy();
  expect(view.queryByTestId("presence-offline")).toBeNull();
});

it("shows a grey dot — not no dot — when the partner is offline", async () => {
  const view = await render(<ChatHeader {...base} />);
  expect(view.getByTestId("presence-offline")).toBeTruthy();
  expect(view.queryByTestId("avatar-presence")).toBeNull();
});
