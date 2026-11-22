import { act, fireEvent, render, waitFor } from "@testing-library/react-native";
import React from "react";

const mockReplace = jest.fn();
const mockDismissAll = jest.fn();
jest.mock("expo-router", () => ({
  useRouter: () => ({
    replace: mockReplace,
    back: jest.fn(),
    canDismiss: () => true,
    dismissAll: mockDismissAll,
  }),
  useLocalSearchParams: () => ({ phone: "+380671234567" }),
}));

jest.mock("react-native-safe-area-context", () => ({
  useSafeAreaInsets: () => ({ top: 0, bottom: 0, left: 0, right: 0 }),
}));

const mockVerify = jest.fn();
let mockPending = false;
let mockVerifyError: Error | null = null;
const mockReset = jest.fn();

jest.mock("@/hooks/useAuth", () => ({
  useVerifyPhoneCode: () => ({
    mutate: mockVerify,
    reset: mockReset,
    get isPending() {
      return mockPending;
    },
    get error() {
      return mockVerifyError;
    },
  }),
  useRequestPhoneCode: () => ({ mutate: jest.fn(), isPending: false, error: null }),
}));

jest.mock("@/i18n/useT", () => ({
  useT: () => (key: string) => key,
  useUiLang: () => "en",
}));

import VerifyScreen from "@/app/(auth)/verify";
import { CodeInput } from "@/components/CodeInput";

const PAUSE_MS = 500;

const type = (input: unknown, text: string) =>
  act(async () => fireEvent.changeText(input as never, text));

beforeEach(() => {
  mockVerify.mockClear();
  mockReplace.mockClear();
  mockDismissAll.mockClear();
  mockReset.mockClear();
  mockPending = false;
  mockVerifyError = null;
});

describe("CodeInput's completion signal", () => {
  function Harness({ initial = "", onComplete }: { initial?: string; onComplete: jest.Mock }) {
    const [code, setCode] = React.useState(initial);
    return <CodeInput value={code} onChange={setCode} onComplete={onComplete} length={6} />;
  }

  it("hands over the finished code, not the parent's stale copy", async () => {
    const onComplete = jest.fn();
    const { getByTestId } = await render(<Harness onComplete={onComplete} />);

    await type(getByTestId("code-input"), "481592");

    expect(onComplete).toHaveBeenCalledWith("481592");
  });

  it("says nothing until the last digit", async () => {
    const onComplete = jest.fn();
    const { getByTestId } = await render(<Harness onComplete={onComplete} />);

    await type(getByTestId("code-input"), "48159");

    expect(onComplete).not.toHaveBeenCalled();
  });

  it("does not fire again on a field that is already full", async () => {
    const onComplete = jest.fn();
    const { getByTestId } = await render(<Harness initial="481592" onComplete={onComplete} />);

    await type(getByTestId("code-input"), "481592");

    expect(onComplete).not.toHaveBeenCalled();
  });
});

describe("the verify screen", () => {
  it("submits the code without waiting for a button press", async () => {
    const { getByTestId } = await render(<VerifyScreen />);

    await type(getByTestId("code-input"), "481592");

    expect(mockVerify).toHaveBeenCalledTimes(1);
    expect(mockVerify.mock.calls[0][0]).toEqual({ phone: "+380671234567", code: "481592" });
  });

  it("shows the code was accepted before the screen goes", async () => {
    const { getByTestId } = await render(<VerifyScreen />);
    await type(getByTestId("code-input"), "481592");
    await act(async () => mockVerify.mock.calls[0][1].onSuccess({ is_new_user: false }));

    expect(mockReplace).not.toHaveBeenCalled();

    await waitFor(() => expect(mockReplace).toHaveBeenCalledWith("/"));
  });

  it("sends a new account on to the reading language step instead", async () => {
    const { getByTestId } = await render(<VerifyScreen />);
    await type(getByTestId("code-input"), "481592");
    await act(async () => mockVerify.mock.calls[0][1].onSuccess({ is_new_user: true }));

    await waitFor(() => expect(mockReplace).toHaveBeenCalledWith("/(auth)/reading"));
  });

  it("leaves nothing behind the reading step to go back to — the person is signed in", async () => {
    const { getByTestId } = await render(<VerifyScreen />);
    await type(getByTestId("code-input"), "481592");
    await act(async () => mockVerify.mock.calls[0][1].onSuccess({ is_new_user: true }));

    await waitFor(() => expect(mockReplace).toHaveBeenCalledWith("/(auth)/reading"));
    expect(mockDismissAll).toHaveBeenCalledTimes(1);
    expect(mockDismissAll.mock.invocationCallOrder[0]).toBeLessThan(
      mockReplace.mock.invocationCallOrder[0],
    );
  });

  it("ignores a second submission during that pause", async () => {
    const { getByTestId, getByText } = await render(<VerifyScreen />);
    await type(getByTestId("code-input"), "481592");
    await act(async () => mockVerify.mock.calls[0][1].onSuccess({ is_new_user: false }));

    await act(async () => fireEvent.press(getByText("action_verify")));

    expect(mockVerify).toHaveBeenCalledTimes(1);
  });

  it("refuses a second submission while one is in flight", async () => {
    const { getByTestId, getByText } = await render(<VerifyScreen />);

    await type(getByTestId("code-input"), "481592");
    mockPending = true;
    await act(async () => fireEvent.press(getByText("action_verify")));

    expect(mockVerify).toHaveBeenCalledTimes(1);
  });

  it("tries again after a wrong code is corrected", async () => {
    const { getByTestId } = await render(<VerifyScreen />);

    await type(getByTestId("code-input"), "481592");
    mockVerifyError = new Error("wrong");
    await type(getByTestId("code-input"), "48159");
    await type(getByTestId("code-input"), "481593");

    expect(mockVerify).toHaveBeenCalledTimes(2);
    expect(mockVerify.mock.calls[1][0].code).toBe("481593");
  });

  it("still verifies from the button, for a retry the code did not change", async () => {
    const { getByTestId, getByText } = await render(<VerifyScreen />);

    await type(getByTestId("code-input"), "481592");
    mockVerify.mockClear();
    await act(async () => fireEvent.press(getByText("action_verify")));

    expect(mockVerify.mock.calls[0][0].code).toBe("481592");
  });
  it("does not navigate a screen that was left during the pause", async () => {
    const view = await render(<VerifyScreen />);
    await type(view.getByTestId("code-input"), "481592");
    await act(async () => mockVerify.mock.calls[0][1].onSuccess({ is_new_user: false }));

    view.unmount();
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, PAUSE_MS * 2));
    });

    expect(mockReplace).not.toHaveBeenCalled();
  });

});
