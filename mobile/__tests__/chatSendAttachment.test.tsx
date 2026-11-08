import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, waitFor } from "@testing-library/react-native";
import React from "react";
import { FlatList } from "react-native";

const PHOTO = {
  id: "att-1",
  kind: "image",
  file_name: "IMG_0042.jpg",
  content_type: "image/jpeg",
  size_bytes: 812_000,
  width: 1600,
  height: 1200,
};

const mockPickPhoto = jest.fn(async () => ({
  uri: "file:///tmp/out.jpg",
  name: "IMG_0042.jpg",
  mimeType: "image/jpeg",
}));
const mockUpload = jest.fn(async () => PHOTO);

jest.mock("@/services/attachments", () => ({
  pickPhoto: () => mockPickPhoto(),
  pickDocument: jest.fn(async () => null),
  pickCamera: jest.fn(async () => null),
  uploadAttachment: () => mockUpload(),
  attachmentSource: (id: string) => ({ uri: `https://verba.test/api/attachments/${id}` }),
}));

jest.mock("@/services/token", () => ({ getToken: async () => null }));

jest.mock("expo-router", () => ({
  Stack: { Screen: () => null },
  useIsFocused: () => true,
  useLocalSearchParams: () => ({ chatId: "c1" }),
  useRouter: () => ({ push: jest.fn(), back: jest.fn(), replace: jest.fn() }),
}));

jest.mock("react-native-safe-area-context", () => ({
  useSafeAreaInsets: () => ({ top: 0, bottom: 0, left: 0, right: 0 }),
}));

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: { id: "me", display_name: "Me", reading_language: "uk" } }),
}));

jest.mock("@/hooks/useChats", () => ({
  chatTitle: () => "Pierre",
  useChats: () => ({
    data: [
      {
        id: "c1",
        style_preference: "auto",
        participants: [
          { id: "me", display_name: "Me", reading_language: "uk" },
          { id: "partner", display_name: "Pierre", reading_language: "fr" },
        ],
      },
    ],
  }),
  useMarkRead: () => ({ mutate: jest.fn() }),
  useSetChatStyle: () => ({ mutate: jest.fn() }),
}));

jest.mock("@/hooks/useMessages", () => ({
  useMessages: () => ({
    data: { pages: [{ messages: [], events: [] }] },
    isLoading: false,
    fetchNextPage: jest.fn(),
    hasNextPage: false,
    isFetchingNextPage: false,
    fetchPreviousPage: jest.fn(),
    hasPreviousPage: false,
    isFetchingPreviousPage: false,
  }),
  useDeleteMessage: () => ({ mutate: jest.fn() }),
  useEditMessage: () => ({ mutate: jest.fn() }),
  canEdit: jest.requireActual("@/hooks/useMessages").canEdit,
  useRequestTranslation: () => ({ mutate: jest.fn() }),
}));

jest.mock("@/hooks/usePresence", () => ({ useIsOnline: () => false }));
jest.mock("@/hooks/useTyping", () => ({
  useWhoIsTyping: () => [],
  useSendTyping: () => jest.fn(),
}));
jest.mock("@/hooks/useContacts", () => ({ useAliases: () => new Map() }));
jest.mock("@/services/notifications", () => ({ openChat: jest.fn(), closeChat: jest.fn() }));

const mockSend = jest.fn((_frame: unknown) => true);
let reconnected: (() => void) | null = null;
jest.mock("@/services/ws", () => ({
  chatSocket: {
    send: (frame: unknown) => mockSend(frame),
    subscribe: jest.fn(() => jest.fn()),
    onReconnect: jest.fn((fn: () => void) => {
      reconnected = fn;
      return jest.fn();
    }),
  },
}));

import ChatScreen from "@/app/chat/[chatId]";

let client: QueryClient;

jest.spyOn(FlatList.prototype, "scrollToOffset").mockImplementation(() => {});

beforeEach(() => {
  jest.clearAllMocks();
  mockSend.mockReturnValue(true);
  reconnected = null;
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
});

afterEach(() => client.clear());

async function openWithPhoto() {
  const view = await render(
    <QueryClientProvider client={client}>
      <ChatScreen />
    </QueryClientProvider>,
  );
  await fireEvent.press(view.getByTestId("attach-button"));
  await fireEvent.press(view.getByTestId("attach-gallery"));
  await waitFor(() => expect(view.getByTestId("attachment-draft")).toBeTruthy());
  return view;
}

const lastFrame = () => mockSend.mock.calls.at(-1)?.[0] as any;

it("puts the uploaded file's id on the frame that leaves the device", async () => {
  const view = await openWithPhoto();

  await fireEvent.press(view.getByTestId("send-button"));

  expect(lastFrame().type).toBe("message.send");
  expect(lastFrame().payload).toMatchObject({ chat_id: "c1", text: "", attachment_id: "att-1" });
});

it("shows the photo in the bubble that is still on its way", async () => {
  const view = await openWithPhoto();

  await fireEvent.press(view.getByTestId("send-button"));

  await waitFor(() => expect(view.getByText("надсилання…")).toBeTruthy());
  expect(view.getByTestId("attachment-photo")).toBeTruthy();
});

it("sends the same message again by itself once the connection is back", async () => {
  const view = await openWithPhoto();
  await fireEvent.press(view.getByTestId("send-button"));
  await waitFor(() => expect(view.getByText("надсилання…")).toBeTruthy());
  const sent = lastFrame().payload;
  mockSend.mockClear();

  await act(async () => reconnected?.());

  expect(lastFrame().payload).toEqual(sent);
  expect(view.getByText("надсилання…")).toBeTruthy();
  expect(view.queryByText("Спробувати ще раз")).toBeNull();
});

it("still has the file to send when the message is tried again", async () => {
  const view = await openWithPhoto();
  await fireEvent.press(view.getByTestId("send-button"));
  await waitFor(() => expect(view.getByText("надсилання…")).toBeTruthy());

  mockSend.mockReturnValue(false);
  await act(async () => reconnected?.());
  mockSend.mockReturnValue(true);
  await waitFor(() => expect(view.getByText("Спробувати ще раз")).toBeTruthy());
  mockSend.mockClear();
  await fireEvent.press(view.getByText("Спробувати ще раз"));

  expect(lastFrame().payload.attachment_id).toBe("att-1");
});

it("sends a plain message with no file attached to it", async () => {
  const view = await render(
    <QueryClientProvider client={client}>
      <ChatScreen />
    </QueryClientProvider>,
  );

  await fireEvent.changeText(view.getByPlaceholderText("Повідомлення"), "просто текст");
  await fireEvent.press(view.getByTestId("send-button"));

  expect(lastFrame().payload).toMatchObject({ text: "просто текст", attachment_id: null });
});
