import { act, fireEvent, render } from "@testing-library/react-native";
import React from "react";

jest.mock("@/hooks/useAuth", () => ({
  useSession: () => ({ data: { id: "me", display_name: "Me", reading_language: "uk" } }),
}));

const mockGetToken = jest.fn(async () => "jwt-token" as string | null);
jest.mock("@/services/token", () => ({ getToken: () => mockGetToken() }));

jest.mock("@/services/config", () => ({
  API_URL: "https://verba.test/api",
  API_BASE_URL: "https://verba.test",
  SAME_ORIGIN_API: false,
  apiConfigError: null,
}));

import { formatBytes, photoBox, PHOTO_MAX_HEIGHT, PHOTO_MAX_WIDTH } from "@/components/AttachmentView";
import { MessageBubble } from "@/components/MessageBubble";
import { attachmentSource } from "@/services/attachments";
import type { Attachment } from "@/types/attachment";

const AT = "2026-08-21T09:15:00.000Z";

const photo: Attachment = {
  id: "att-photo",
  kind: "image",
  file_name: "IMG_0042.jpg",
  content_type: "image/jpeg",
  size_bytes: 812_000,
  width: 1600,
  height: 1200,
};

const doc: Attachment = {
  id: "att-doc",
  kind: "file",
  file_name: "Звіт за квартал.pdf",
  content_type: "application/pdf",
  size_bytes: 2_411_724,
  width: null,
  height: null,
};

const t = (key: string) => ({ unit_kb: "КБ", unit_mb: "МБ" })[key] ?? key;

function bubble(attachment: Attachment, text = "") {
  return render(<MessageBubble text={text} createdAt={AT} own={false} attachment={attachment} />);
}

beforeEach(() => {
  jest.clearAllMocks();
  mockGetToken.mockResolvedValue("jwt-token");
});

describe("reaching a protected file from a tag that cannot carry a token", () => {
  it("puts the token in a header where React Native's Image will use it", () => {
    expect(attachmentSource("att-1", "jwt-token")).toEqual({
      uri: "https://verba.test/api/attachments/att-1",
      headers: { Authorization: "Bearer jwt-token" },
    });
  });

  it("sends nothing extra on the web, where the session cookie goes on its own", () => {
    expect(attachmentSource("att-1", null)).toEqual({
      uri: "https://verba.test/api/attachments/att-1",
    });
  });

  it("never puts the token in the URL, which would land in every log on the way", () => {
    const source = attachmentSource("att-1", "jwt-token");

    expect(source.uri).not.toContain("jwt-token");
  });

  it("waits for the token instead of asking for the file without it", async () => {
    let hand!: (token: string) => void;
    mockGetToken.mockReturnValue(new Promise((resolve) => (hand = resolve)));

    const view = await bubble(photo);

    expect(view.queryByTestId("attachment-image")).toBeNull();

    await act(async () => hand("jwt-token"));

    expect(view.getByTestId("attachment-image").props.source).toEqual({
      uri: "https://verba.test/api/attachments/att-photo",
      headers: { Authorization: "Bearer jwt-token" },
    });
  });
});

describe("the space a photo takes before it has arrived", () => {
  it("fits a landscape photo to the width", () => {
    expect(photoBox(1600, 1200)).toEqual({ width: PHOTO_MAX_WIDTH, height: 180 });
  });

  it("fits a portrait photo to the height, so a tall one cannot own the screen", () => {
    expect(photoBox(1200, 1600)).toEqual({ width: 240, height: PHOTO_MAX_HEIGHT });
    expect(photoBox(1000, 4000).height).toBe(PHOTO_MAX_HEIGHT);
  });

  it("leaves a small photo at its own size rather than blowing it up", () => {
    expect(photoBox(120, 90)).toEqual({ width: 120, height: 90 });
  });

  it("still reserves a box when the dimensions were never recorded", () => {
    expect(photoBox(null, null)).toEqual({ width: PHOTO_MAX_WIDTH, height: PHOTO_MAX_WIDTH });
  });

  it("holds that box open while the bytes are still coming", async () => {
    const view = await bubble(photo);

    expect(view.getByTestId("attachment-photo").props.style).toEqual(
      expect.arrayContaining([expect.objectContaining({ width: 240, height: 180 })]),
    );
  });
});

describe("a photo that would not load", () => {
  it("offers another go instead of a grey square that stays grey", async () => {
    const view = await bubble(photo);

    await act(async () => view.getByTestId("attachment-image").props.onError());

    expect(view.getByTestId("retry-attachment")).toBeTruthy();
    expect(view.queryByTestId("attachment-image")).toBeNull();
  });

  it("asks for the picture again, not for the same failed link", async () => {
    const view = await bubble(photo);
    await act(async () => view.getByTestId("attachment-image").props.onError());

    await fireEvent.press(view.getByTestId("retry-attachment"));

    expect(view.getByTestId("attachment-image").props.source).toEqual({
      uri: "https://verba.test/api/attachments/att-photo",
      headers: { Authorization: "Bearer jwt-token" },
    });
    expect(view.queryByTestId("retry-attachment")).toBeNull();
  });
});

describe("a document in a bubble", () => {
  it("names it and says how big it is", async () => {
    const view = await bubble(doc);

    expect(view.getByText("Звіт за квартал.pdf")).toBeTruthy();
    expect(view.getByText(/2[.,]3 МБ/)).toBeTruthy();
  });

  it("counts in whole kilobytes below a megabyte, and never says zero", () => {
    expect(formatBytes(4096, t)).toBe("4 КБ");
    expect(formatBytes(120, t)).toBe("1 КБ");
    expect(formatBytes(1024 * 1024, t)).toBe("1 МБ");
  });
});

describe("a caption, or none at all", () => {
  it("shows the caption under the photo", async () => {
    const view = await bubble(photo, "ось графік на понеділок");

    expect(view.getByText("ось графік на понеділок")).toBeTruthy();
  });

  it("leaves no empty line where a caption was not written", async () => {
    const view = await bubble(photo);

    expect(view.queryByText("")).toBeNull();
  });
});


describe("a voice message", () => {
  const voice: Attachment = {
    id: "att-voice",
    kind: "audio",
    file_name: "voice.m4a",
    content_type: "audio/mp4",
    size_bytes: 48_000,
    duration_ms: 23_400,
  };

  it("is a player with its length, not a file with a size", async () => {
    const view = await bubble(voice);

    expect(view.queryByTestId("voice-player")).not.toBeNull();
    expect(view.queryByTestId("attachment-file")).toBeNull();
    expect(view.getByTestId("voice-time").props.children).toBe("0:00 / 0:23");
  });

  it("shows no document actions and no photo", async () => {
    const view = await bubble(voice);

    expect(view.queryByTestId("attachment-photo")).toBeNull();
    expect(view.queryByTestId("attachment-more")).toBeNull();
  });
});
