import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, waitFor } from "@testing-library/react-native";
import React from "react";

import { ACK_TIMEOUT_MS, pendingKey } from "@/hooks/usePending";

const CHAT = "c1";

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
  useSession: () => ({
    data: { id: "me", display_name: "Me", reading_language: "uk", realtime_translation_enabled: true },
  }),
  SESSION_KEY: ["session"],
}));
jest.mock("@/hooks/useChats", () => ({
  ...jest.requireActual("@/hooks/useChats"),
  chatTitle: () => "Partner",
  useChats: () => ({
    data: [{ id: "c1", type: "direct", participants: [{ id: "partner", display_name: "Partner" }] }],
    isFetching: false,
  }),
  useMarkRead: () => ({ mutate: jest.fn() }),
  useSetChatStyle: () => ({ mutate: jest.fn() }),
}));
jest.mock("@/hooks/useMessages", () => ({
  ...jest.requireActual("@/hooks/useMessages"),
  useMessages: () => ({
    data: { pages: [{ messages: [], events: [] }] },
    isLoading: false,
    fetchNextPage: jest.fn(),
    hasNextPage: false,
    isFetchingNextPage: false,
  }),
  useDeleteMessage: () => ({ mutate: jest.fn() }),
  useEditMessage: () => ({ mutate: jest.fn() }),
  useRequestTranslation: () => ({ mutate: jest.fn() }),
}));
jest.mock("@/hooks/useContacts", () => ({ useAliases: () => new Map() }));
jest.mock("@/hooks/usePresence", () => ({ useIsOnline: () => false }));
jest.mock("@/hooks/useTyping", () => ({
  useWhoIsTyping: () => [],
  useSendTyping: () => jest.fn(),
}));
jest.mock("@/services/notifications", () => ({ openChat: jest.fn(), closeChat: jest.fn() }));

const mockSend = jest.fn((_frame: unknown) => true);
jest.mock("@/services/ws", () => ({
  chatSocket: {
    send: (frame: unknown) => mockSend(frame),
    subscribe: jest.fn(() => jest.fn()),
    onReconnect: jest.fn(() => jest.fn()),
  },
}));

import ChatScreen from "@/app/chat/[chatId]";

let client: QueryClient;

beforeEach(() => {
  mockSend.mockClear().mockReturnValue(true);
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
});

afterEach(() => client.clear());

async function openChatScreen() {
  return await render(
    <QueryClientProvider client={client}>
      <ChatScreen />
    </QueryClientProvider>,
  );
}

async function sendSomething(view: Awaited<ReturnType<typeof openChatScreen>>) {
  await fireEvent.changeText(view.getByPlaceholderText("Повідомлення"), "не загубись");
  await fireEvent.press(view.getByTestId("send-button"));
  await waitFor(() => expect(view.getByText("надсилання…")).toBeTruthy());
}

it("tells an empty chat how it works, and steps aside for the first message", async () => {
  const view = await openChatScreen();

  expect(view.getByTestId("chat-empty").props.children).toBe(
    "Пишіть своєю мовою — Partner отримає переклад автоматично.",
  );

  await sendSomething(view);
  expect(view.queryByTestId("chat-empty")).toBeNull();
  view.unmount();
});

it("keeps a message that is still on its way when the chat is left and opened again", async () => {
  const first = await openChatScreen();
  await sendSomething(first);

  first.unmount();
  const second = await openChatScreen();

  expect(second.getByText("не загубись")).toBeTruthy();
  second.unmount();
});

it("stops promising delivery when the answer never came", async () => {
  const longAgo = new Date(Date.now() - ACK_TIMEOUT_MS - 1000).toISOString();
  client.setQueryData(pendingKey(CHAT), [
    {
      client_msg_id: "waiting-forever",
      text: "тишина",
      created_at: longAgo,
      attempted_at: longAgo,
    },
  ]);

  const view = await openChatScreen();

  await waitFor(() => expect(view.getByText("Спробувати ще раз")).toBeTruthy());
});
