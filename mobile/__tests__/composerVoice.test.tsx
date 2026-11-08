import { fireEvent, render, waitFor } from "@testing-library/react-native";
import React from "react";

const mockSession = { id: "me", display_name: "Me", reading_language: "uk", voice_messages: true };

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: mockSession }),
}));

const mockUpload = jest.fn();

jest.mock("@/services/attachments", () => ({
  pickPhoto: jest.fn(),
  pickDocument: jest.fn(),
  pickCamera: jest.fn(),
  uploadAttachment: (...args: unknown[]) => mockUpload(...args),
  UnsupportedImageError: class extends Error {},
  CameraDeniedError: class extends Error {},
}));

const mockDiscard = jest.fn();

jest.mock("@/services/voiceRecorder", () => ({
  ...jest.requireActual("@/services/voiceRecorder"),
  discardRecording: (...args: unknown[]) => mockDiscard(...args),
}));

const mockVoice = {
  state: "idle" as string,
  elapsedMs: 0,
  problem: null as string | null,
  start: jest.fn(async () => {}),
  finish: jest.fn(),
  cancel: jest.fn(async () => {}),
  openSettings: jest.fn(),
  dismissProblem: jest.fn(),
};

jest.mock("@/hooks/useVoiceRecorder", () => ({ useVoiceRecorder: () => mockVoice }));

import { Composer } from "@/components/Composer";
import { ApiError } from "@/services/api";

const RECORDING = { uri: "file:///cache/voice.m4a", durationMs: 23_400, mimeType: "audio/mp4" };
const UPLOADED = { id: "att-voice", kind: "audio", duration_ms: 23_400 };

async function renderComposer(props: Partial<React.ComponentProps<typeof Composer>> = {}) {
  const onSend = jest.fn(() => true);
  const view = await render(
    <Composer onSend={onSend} onTyping={jest.fn()} bottomInset={0} {...props} />,
  );
  return { view, onSend };
}

beforeEach(() => {
  jest.clearAllMocks();
  mockSession.voice_messages = true;
  Object.assign(mockVoice, { state: "idle", elapsedMs: 0, problem: null });
  mockVoice.finish.mockImplementation(async () => {
    mockVoice.state = "idle";
    return RECORDING;
  });
  mockUpload.mockResolvedValue(UPLOADED);
});

describe("the microphone button", () => {
  it("takes the place of send while the field is empty", async () => {
    const { view } = await renderComposer();

    expect(view.queryByTestId("mic-button")).not.toBeNull();
    expect(view.queryByTestId("send-button")).toBeNull();
  });

  it("is not drawn when the server says it cannot take recordings", async () => {
    mockSession.voice_messages = false;
    const { view } = await renderComposer();

    expect(view.queryByTestId("mic-button")).toBeNull();
    expect(view.queryByTestId("send-button")).not.toBeNull();
  });

  it("is not drawn when the server has not said anything, as with an older server", async () => {
    delete (mockSession as { voice_messages?: boolean }).voice_messages;
    const { view } = await renderComposer();

    expect(view.queryByTestId("mic-button")).toBeNull();
  });

  it("gives way to send as soon as there is text", async () => {
    const { view } = await renderComposer();

    await fireEvent.changeText(view.getByPlaceholderText(/./), "привіт");

    expect(view.queryByTestId("mic-button")).toBeNull();
    expect(view.queryByTestId("send-button")).not.toBeNull();
  });

  it("is not there while a message is being edited", async () => {
    const { view } = await renderComposer({ editing: { id: "m1", text: "було" } });

    expect(view.queryByTestId("mic-button")).toBeNull();
  });

  it("starts a recording when pressed", async () => {
    const { view } = await renderComposer();

    await fireEvent.press(view.getByTestId("mic-button"));

    expect(mockVoice.start).toHaveBeenCalledTimes(1);
  });
});

describe("while recording", () => {
  it("replaces the field with the timer, cancel and send", async () => {
    Object.assign(mockVoice, { state: "recording", elapsedMs: 23_400 });
    const { view } = await renderComposer();

    expect(view.getByTestId("voice-timer").props.children).toBe("0:23");
    expect(view.queryByTestId("send-button")).toBeNull();
    expect(view.queryByTestId("attach-button")).toBeNull();
    expect(view.getByTestId("voice-send")).toBeTruthy();
  });

  it("throws the recording away when cancelled", async () => {
    Object.assign(mockVoice, { state: "recording", elapsedMs: 2000 });
    const { view, onSend } = await renderComposer();

    await fireEvent.press(view.getByTestId("voice-cancel"));

    expect(mockVoice.cancel).toHaveBeenCalledTimes(1);
    expect(mockUpload).not.toHaveBeenCalled();
    expect(onSend).not.toHaveBeenCalled();
  });
});

describe("sending", () => {
  async function sendARecording(onSend = jest.fn(() => true)) {
    Object.assign(mockVoice, { state: "recording", elapsedMs: 23_400 });
    const view = await render(
      <Composer onSend={onSend} onTyping={jest.fn()} bottomInset={0} />,
    );
    await fireEvent.press(view.getByTestId("voice-send"));
    return { view, onSend };
  }

  it("uploads the file with its length and sends a message with no text", async () => {
    const { onSend } = await sendARecording();

    await waitFor(() => expect(onSend).toHaveBeenCalledTimes(1));
    expect(mockUpload).toHaveBeenCalledWith(
      { uri: RECORDING.uri, name: "voice.m4a", mimeType: "audio/mp4" },
      expect.objectContaining({ durationMs: 23_400 }),
    );
    expect(onSend).toHaveBeenCalledWith("", UPLOADED);
  });

  it("deletes the local file once the message has gone", async () => {
    const { onSend } = await sendARecording();

    await waitFor(() => expect(onSend).toHaveBeenCalled());
    expect(mockDiscard).toHaveBeenCalledWith(RECORDING.uri);
  });

  it("sends nothing for a recording too short to keep", async () => {
    mockVoice.finish.mockImplementation(async () => {
      mockVoice.state = "idle";
      return null;
    });

    const { onSend } = await sendARecording();

    expect(mockUpload).not.toHaveBeenCalled();
    expect(onSend).not.toHaveBeenCalled();
  });

  it("shows the upload and lets it be cancelled, deleting the file", async () => {
    let aborted = false;
    mockUpload.mockImplementation((_file, { signal }) => {
      signal.addEventListener("abort", () => (aborted = true));
      return new Promise(() => {});
    });

    const { view, onSend } = await sendARecording();
    await waitFor(() => expect(view.getByTestId("voice-progress")).toBeTruthy());
    expect(view.queryByTestId("voice-send")).toBeNull();

    await fireEvent.press(view.getByTestId("voice-cancel"));

    expect(aborted).toBe(true);
    expect(mockDiscard).toHaveBeenCalledWith(RECORDING.uri);
    expect(onSend).not.toHaveBeenCalled();
    expect(view.queryByTestId("voice-bar")).toBeNull();
  });

  it("deletes the local file when the screen is left during the upload", async () => {
    mockUpload.mockImplementation(() => new Promise(() => {}));
    const { view } = await sendARecording();
    await waitFor(() => expect(view.getByTestId("voice-progress")).toBeTruthy());

    await view.unmount();

    expect(mockDiscard).toHaveBeenCalledWith(RECORDING.uri);
  });

  it("deletes the file of a recording that finishes after the screen was left", async () => {
    let release!: () => void;
    mockVoice.finish.mockImplementation(
      () => new Promise((resolve) => (release = () => resolve(RECORDING))),
    );
    Object.assign(mockVoice, { state: "recording", elapsedMs: 23_400 });
    const view = await render(<Composer onSend={jest.fn()} onTyping={jest.fn()} bottomInset={0} />);
    await fireEvent.press(view.getByTestId("voice-send"));

    await view.unmount();
    release();

    await waitFor(() => expect(mockDiscard).toHaveBeenCalledWith(RECORDING.uri));
    expect(mockUpload).not.toHaveBeenCalled();
  });

  it("keeps the recording and offers a retry when the network fails", async () => {
    mockUpload.mockRejectedValueOnce(new ApiError(0, "network", "down"));

    const { view, onSend } = await sendARecording();
    await waitFor(() => expect(view.getByTestId("voice-retry")).toBeTruthy());
    expect(mockDiscard).not.toHaveBeenCalled();

    await fireEvent.press(view.getByTestId("voice-retry"));

    await waitFor(() => expect(onSend).toHaveBeenCalledWith("", UPLOADED));
    expect(mockUpload).toHaveBeenCalledTimes(2);
  });

  it("does not upload again when only the socket was down", async () => {
    const onSend = jest.fn().mockReturnValueOnce(false).mockReturnValue(true);

    const { view } = await sendARecording(onSend);
    await waitFor(() => expect(view.getByTestId("voice-retry")).toBeTruthy());
    expect(mockUpload).toHaveBeenCalledTimes(1);

    await fireEvent.press(view.getByTestId("voice-retry"));

    await waitFor(() => expect(onSend).toHaveBeenCalledTimes(2));
    expect(mockUpload).toHaveBeenCalledTimes(1);
  });

  it("says a recording is too long in its own words and offers no useless retry", async () => {
    mockUpload.mockRejectedValue(new ApiError(413, "voice_too_long", "too long"));

    const { view } = await sendARecording();

    await waitFor(() => expect(view.getByTestId("voice-error")).toBeTruthy());
    expect(view.getByTestId("voice-error").props.children).toMatch(/5/);
    expect(view.queryByTestId("voice-retry")).toBeNull();
  });
});

describe("when the microphone cannot be used", () => {
  it("explains a refusal that can still be changed, without a settings button", async () => {
    mockVoice.problem = "denied";
    const { view } = await renderComposer();

    expect(view.getByTestId("voice-problem")).toBeTruthy();
    expect(view.queryByTestId("voice-open-settings")).toBeNull();
  });

  it("sends the person to the settings when the phone will not ask again", async () => {
    mockVoice.problem = "blocked";
    const { view } = await renderComposer();

    await fireEvent.press(view.getByTestId("voice-open-settings"));

    expect(mockVoice.openSettings).toHaveBeenCalledTimes(1);
  });
});
