import { fireEvent, render, waitFor } from "@testing-library/react-native";
import React from "react";
import { Share } from "react-native";

const mockCopy = jest.fn((_text: string) => true);
jest.mock("@/services/clipboard", () => ({ copyText: (text: string) => mockCopy(text) }));
jest.mock("@/i18n/useT", () => ({
  useT: () => (key: string) => (key === "invite_message" ? "join me {url}" : key),
  useUiLang: () => "uk",
}));

import { INVITE_URL, InviteCard } from "@/components/InviteCard";

afterEach(() => jest.restoreAllMocks());

it("shares an invitation that carries the link to Verba", async () => {
  const share = jest.spyOn(Share, "share").mockResolvedValue({ action: "sharedAction" });
  const view = await render(<InviteCard />);

  await fireEvent.press(view.getByTestId("invite-button"));

  expect(share).toHaveBeenCalledWith({ message: `join me ${INVITE_URL}` });
});

it("copies the invitation where there is no share sheet, and says so", async () => {
  jest.spyOn(Share, "share").mockRejectedValue(new Error("not supported"));
  const view = await render(<InviteCard />);

  await fireEvent.press(view.getByTestId("invite-button"));

  await waitFor(() => expect(view.getByText("invite_copied")).toBeTruthy());
  expect(mockCopy).toHaveBeenCalledWith(`join me ${INVITE_URL}`);
});
