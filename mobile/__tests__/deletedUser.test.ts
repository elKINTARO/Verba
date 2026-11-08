import { chatTitle } from "@/hooks/useChats";

const t = (key: "chat_fallback_title" | "deleted_user") =>
  ({ chat_fallback_title: "Chat", deleted_user: "Deleted user" })[key];

const ME = "me-1";

it("names the counterpart while they still exist", () => {
  const chat = {
    title: null,
    type: "direct",
    participants: [
      { id: ME, display_name: "Olena" },
      { id: "other", display_name: "Pierre" },
    ],
  };
  expect(chatTitle(chat, ME, t)).toBe("Pierre");
});

it("says the account is gone once the counterpart is deleted", () => {
  const chat = { title: null, type: "direct", participants: [{ id: ME, display_name: "Olena" }] };
  expect(chatTitle(chat, ME, t)).toBe("Deleted user");
});

it("keeps the generic label for a group with no title", () => {
  const chat = { title: null, type: "group", participants: [{ id: ME, display_name: "Olena" }] };
  expect(chatTitle(chat, ME, t)).toBe("Chat");
});

it("an explicit title always wins", () => {
  const chat = { title: "Release crew", type: "group", participants: [] };
  expect(chatTitle(chat, ME, t)).toBe("Release crew");
});
