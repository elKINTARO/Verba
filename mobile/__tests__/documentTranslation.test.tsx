import { fireEvent, render } from "@testing-library/react-native";
import React from "react";

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: { id: "me", display_name: "Me", reading_language: "uk" } }),
}));

jest.mock("@/services/token", () => ({ getToken: async () => "jwt-token" }));

jest.mock("@/services/config", () => ({
  API_URL: "https://verba.test/api",
  API_BASE_URL: "https://verba.test",
  SAME_ORIGIN_API: false,
  apiConfigError: null,
}));

import { MessageBubble } from "@/components/MessageBubble";
import { STRINGS } from "@/i18n/strings";
import type { Attachment, DocumentTranslation } from "@/types/attachment";

const AT = "2026-09-11T09:15:00.000Z";
const DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document";

const uk = (key: keyof typeof STRINGS) => STRINGS[key].uk;

function contract(translation: DocumentTranslation | null = null): Attachment {
  return {
    id: "att-doc",
    kind: "file",
    file_name: "Договір.docx",
    content_type: DOCX,
    size_bytes: 42_000,
    width: null,
    height: null,
    translation,
  };
}

async function bubble(attachment: Attachment, handlers: Record<string, jest.Mock> = {}) {
  const onOpenAttachment = handlers.onOpenAttachment ?? jest.fn();
  const onTranslateDocument = handlers.onTranslateDocument ?? jest.fn();
  const onOpenDocumentTranslation = handlers.onOpenDocumentTranslation ?? jest.fn();
  const onOpenActions = handlers.onOpenActions;
  const view = await render(
    <MessageBubble
      text=""
      createdAt={AT}
      own={false}
      attachment={attachment}
      onOpenAttachment={onOpenAttachment}
      onTranslateDocument={onTranslateDocument}
      onOpenDocumentTranslation={onOpenDocumentTranslation}
      onOpenActions={onOpenActions}
    />,
  );
  return { view, onOpenAttachment, onTranslateDocument, onOpenDocumentTranslation, onOpenActions };
}

describe("the three states a document bubble can be in", () => {
  it("offers to translate a document nobody has translated", async () => {
    const { view } = await bubble(contract());

    expect(view.getByText(uk("doc_translate"))).toBeTruthy();
    expect(view.queryByTestId("document-translating")).toBeNull();
    expect(view.queryByTestId("open-translation")).toBeNull();
  });

  it("says it is working, and offers nothing to press, while it is", async () => {
    const { view } = await bubble(contract({ status: "pending", target_lang: "uk" }));

    expect(view.getByText(uk("doc_translating"))).toBeTruthy();
    expect(view.queryByTestId("translate-document")).toBeNull();
    expect(view.queryByTestId("open-translation")).toBeNull();
  });

  it("offers the translation once there is one", async () => {
    const { view } = await bubble(contract({ status: "done", target_lang: "uk" }));

    expect(view.getByText(uk("doc_open_translation"))).toBeTruthy();
    expect(view.queryByTestId("document-translating")).toBeNull();
  });

  it("offers to try again after a translation that did not work", async () => {
    const { view } = await bubble(contract({ status: "failed", target_lang: "uk" }));

    expect(view.getByText(uk("doc_translate"))).toBeTruthy();
  });
});

describe("a failure says which failure it was — step 4.3", () => {
  it("asks for another try when the fault was not the file's", async () => {
    const { view } = await bubble(contract({ status: "failed", target_lang: "uk", failure: null }));

    expect(view.getByText(uk("doc_failed_retry"))).toBeTruthy();
    expect(view.getByTestId("translate-document")).toBeTruthy();
  });

  it("says a document is too long, and offers no press that would fail again", async () => {
    const { view } = await bubble(
      contract({ status: "failed", target_lang: "uk", failure: "document_too_large" }),
    );

    expect(view.getByText(uk("doc_too_large"))).toBeTruthy();
    expect(view.queryByTestId("translate-document")).toBeNull();
  });

  it("says a scan is a scan, and offers no press that would fail again", async () => {
    const { view } = await bubble(
      contract({ status: "failed", target_lang: "uk", failure: "document_unreadable" }),
    );

    expect(view.getByText(uk("doc_unreadable"))).toBeTruthy();
    expect(view.queryByTestId("translate-document")).toBeNull();
  });

  it("says the budget is spent, and keeps the press for tomorrow", async () => {
    const { view } = await bubble(
      contract({ status: "failed", target_lang: "uk", failure: "translation_budget_spent" }),
    );

    expect(view.getByText(uk("doc_budget_spent"))).toBeTruthy();
    expect(view.getByTestId("translate-document")).toBeTruthy();
  });

  it("treats a reason it does not know as worth another try", async () => {
    const { view } = await bubble(
      contract({ status: "failed", target_lang: "uk", failure: "something_new" }),
    );

    expect(view.getByText(uk("doc_failed_retry"))).toBeTruthy();
    expect(view.getByTestId("translate-document")).toBeTruthy();
  });

  it("uses four different sentences, not one word for all of them", () => {
    const sentences = new Set(
      (["doc_failed_retry", "doc_too_large", "doc_unreadable", "doc_budget_spent"] as const).map(
        uk,
      ),
    );

    expect(sentences.size).toBe(4);
  });
});

describe("the original is never more than one tap away — trap П5", () => {
  it.each([
    ["nobody has asked", null],
    ["it is being translated", { status: "pending", target_lang: "uk" }],
    ["the translation is ready", { status: "done", target_lang: "uk" }],
    ["the translation failed", { status: "failed", target_lang: "uk" }],
  ])("opens the original from the bubble while %s", async (_why, translation) => {
    const { view, onOpenAttachment } = await bubble(
      contract(translation as DocumentTranslation | null),
    );

    fireEvent.press(view.getByTestId("attachment-file"));

    expect(onOpenAttachment).toHaveBeenCalledTimes(1);
  });

  it("keeps the original under its own name, never the translated one", async () => {
    const { view } = await bubble(contract({ status: "done", target_lang: "uk" }));

    expect(view.getByText("Договір.docx")).toBeTruthy();
  });

  it("says which one is the original, but only once there are two", async () => {
    const alone = (await bubble(contract())).view;
    const beside = (await bubble(contract({ status: "done", target_lang: "uk" }))).view;

    expect(alone.queryByText(new RegExp(uk("original_label")))).toBeNull();
    expect(beside.getByText(new RegExp(uk("original_label")))).toBeTruthy();
  });
});

describe("which files are offered at all", () => {
  it("presses through to the caller rather than deciding anything itself", async () => {
    const { view, onTranslateDocument } = await bubble(contract());

    fireEvent.press(view.getByTestId("translate-document"));

    expect(onTranslateDocument).toHaveBeenCalledTimes(1);
  });

  it("opens the translation through the caller too", async () => {
    const { view, onOpenDocumentTranslation } = await bubble(
      contract({ status: "done", target_lang: "uk" }),
    );

    fireEvent.press(view.getByTestId("open-translation"));

    expect(onOpenDocumentTranslation).toHaveBeenCalledTimes(1);
  });

  it("never offers to translate a photograph", async () => {
    const photo: Attachment = {
      id: "att-photo",
      kind: "image",
      file_name: "IMG_0042.jpg",
      content_type: "image/jpeg",
      size_bytes: 812_000,
      width: 1600,
      height: 1200,
    };

    const { view } = await bubble(photo);

    expect(view.queryByTestId("translate-document")).toBeNull();
  });

  it("never offers to translate a kind of file the server would refuse", async () => {
    const archive = { ...contract(), file_name: "архів.zip", content_type: "application/zip" };

    const { view } = await bubble(archive);

    expect(view.queryByTestId("translate-document")).toBeNull();
    expect(view.getByTestId("attachment-file")).toBeTruthy();
  });

  it("offers nothing where the screen has nothing to offer", async () => {
    const view = await render(
      <MessageBubble text="" createdAt={AT} own={false} attachment={contract()} />,
    );

    expect(view.queryByTestId("translate-document")).toBeNull();
  });
});

describe("a message carrying a file can be answered, reacted to and forwarded like any other", () => {
  it("opens the same menu a tap on a text message opens", async () => {
    const onOpenActions = jest.fn();
    const { view } = await bubble(contract(), { onOpenActions });

    fireEvent.press(view.getByTestId("attachment-more"));

    expect(onOpenActions).toHaveBeenCalledTimes(1);
  });

  it("does not open the file on the way", async () => {
    const { view, onOpenAttachment } = await bubble(contract(), { onOpenActions: jest.fn() });

    fireEvent.press(view.getByTestId("attachment-more"));

    expect(onOpenAttachment).not.toHaveBeenCalled();
  });

  it("offers no menu where there is none to open", async () => {
    const { view } = await bubble(contract());

    expect(view.queryByTestId("attachment-more")).toBeNull();
  });

  it("says what it is to someone who cannot see three dots", async () => {
    const { view } = await bubble(contract(), { onOpenActions: jest.fn() });

    expect(view.getByLabelText(uk("message_actions"))).toBeTruthy();
  });
});
