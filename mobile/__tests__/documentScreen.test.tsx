import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render } from "@testing-library/react-native";
import React from "react";

jest.mock("expo-router", () => ({
  Stack: { Screen: () => null },
  useLocalSearchParams: () => ({ messageId: "m1", chatId: "c1" }),
  useRouter: () => ({ back: jest.fn(), canGoBack: () => true, replace: jest.fn() }),
}));

jest.mock("react-native-safe-area-context", () => ({
  useSafeAreaInsets: () => ({ top: 0, bottom: 0, left: 0, right: 0 }),
}));

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: { id: "me", display_name: "Me", reading_language: "uk" } }),
}));

const mockAsk = jest.fn();
const mockShareTranslation = jest.fn(async (_attachment: unknown) => {});
const mockShareAttachment = jest.fn(async (_attachment: unknown) => {});
jest.mock("@/services/attachments", () => ({
  ...jest.requireActual("@/services/attachments"),
  requestDocumentTranslation: (id: string) => mockAsk(id),
  shareTranslation: (a: unknown) => mockShareTranslation(a),
  shareAttachment: (a: unknown) => mockShareAttachment(a),
}));

import DocumentScreen from "@/app/document/[messageId]";
import { patchAttachmentTranslation } from "@/hooks/attachmentTranslationCache";
import { messagesKey } from "@/hooks/useMessages";
import { STRINGS } from "@/i18n/strings";
import type { DocumentTranslation } from "@/types/attachment";

const uk = (key: keyof typeof STRINGS) => STRINGS[key].uk;

function seeded(translation: DocumentTranslation | null) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  client.setQueryData(messagesKey("c1"), {
    pageParams: [{}],
    pages: [
      {
        next_cursor: null,
        prev_cursor: null,
        messages: [
          {
            id: "m1",
            chat_id: "c1",
            sender_id: "them",
            source_lang: "en",
            original_text: "",
            style: "neutral",
            reply_to_id: null,
            created_at: "2026-11-20T10:00:00Z",
            translated_text: null,
            deleted_at: null,
            attachment: {
              id: "att",
              kind: "file",
              file_name: "Contract_v3.pdf",
              content_type: "application/pdf",
              size_bytes: 2_500_000,
              translation,
            },
          },
        ],
      },
    ],
  });
  return client;
}

async function open(translation: DocumentTranslation | null) {
  const client = seeded(translation);
  const view = await render(
    <QueryClientProvider client={client}>
      <DocumentScreen />
    </QueryClientProvider>,
  );
  return { view, client };
}

beforeEach(() => {
  mockAsk.mockReset();
  mockShareTranslation.mockClear();
  mockShareAttachment.mockClear();
});

describe("the document screen", () => {
  it("shows the file it is about", async () => {
    const { view } = await open(null);

    expect(view.getByTestId("document-name")).toHaveTextContent("Contract_v3.pdf");
    expect(view.getByText("PDF")).toBeTruthy();
  });

  it("offers to translate a document nobody has translated yet", async () => {
    mockAsk.mockResolvedValue({ status: "pending", target_lang: "uk" });
    const { view } = await open(null);

    await fireEvent.press(view.getByTestId("document-translate"));

    expect(mockAsk).toHaveBeenCalledWith("att");
  });

  it("keeps the open button resting while the translation runs", async () => {
    const { view } = await open({ status: "pending", target_lang: "uk" });

    expect(view.getByTestId("document-status")).toHaveTextContent(uk("doc_translating"));
    expect(view.getByTestId("document-progress")).toBeTruthy();
    expect(view.getByTestId("document-open-translation").props.accessibilityState).toMatchObject({
      disabled: true,
    });
  });

  it("follows the translation when the socket says it is done", async () => {
    const { view, client } = await open({ status: "pending", target_lang: "uk" });

    await act(async () => {
      patchAttachmentTranslation(client, "c1", "m1", "att", { status: "done", target_lang: "uk" });
    });

    expect(view.getByTestId("document-status")).toHaveTextContent(uk("doc_ready"));
    await fireEvent.press(view.getByTestId("document-open-translation"));
    expect(mockShareTranslation).toHaveBeenCalled();
  });

  it("says why a document cannot be translated, and offers no retry when it never can", async () => {
    const { view } = await open({
      status: "failed",
      target_lang: "uk",
      failure: "document_unreadable",
    });

    expect(view.getByTestId("document-failed")).toHaveTextContent(uk("doc_unreadable"));
    expect(view.queryByTestId("document-translate")).toBeNull();
    expect(view.queryByTestId("document-open-translation")).toBeNull();
  });

  it("always lets you open the original", async () => {
    const { view } = await open({ status: "pending", target_lang: "uk" });

    await fireEvent.press(view.getByTestId("document-open-original"));

    expect(mockShareAttachment).toHaveBeenCalled();
  });
});
