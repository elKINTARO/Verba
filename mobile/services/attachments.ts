import * as DocumentPicker from "expo-document-picker";
import { File, Paths } from "expo-file-system";
import * as ImageManipulator from "expo-image-manipulator";
import * as ImagePicker from "expo-image-picker";
import * as Sharing from "expo-sharing";
import { Linking, Platform } from "react-native";

import { apiFetch, ApiError } from "@/services/api";
import { API_URL } from "@/services/config";
import { getToken } from "@/services/token";
import type { Attachment, DocumentTranslation } from "@/types/attachment";

export const MAX_UPLOAD_BYTES = 25 * 1024 * 1024;

export const COMPRESS_MAX_EDGE = 1600;
const COMPRESS_QUALITY = 0.8;

export interface PickedFile {
  uri: string;
  name: string;
  mimeType: string;
}

export function attachmentUrl(id: string): string {
  return `${API_URL}/attachments/${id}`;
}

export function attachmentSource(
  id: string,
  token: string | null,
): { uri: string; headers?: Record<string, string> } {
  const uri = attachmentUrl(id);
  return token ? { uri, headers: { Authorization: `Bearer ${token}` } } : { uri };
}

export function targetSize(
  width: number,
  height: number,
  maxEdge: number = COMPRESS_MAX_EDGE,
): { width?: number; height?: number } | null {
  const longest = Math.max(width, height);
  if (!longest || longest <= maxEdge) return null;
  return width >= height ? { width: maxEdge } : { height: maxEdge };
}

function nameFromUri(uri: string, fallback: string): string {
  const last = uri.split("?")[0].split("/").pop();
  return last && last.includes(".") ? decodeURIComponent(last) : fallback;
}

function asJpegName(name: string): string {
  return name.replace(/\.[^./\\]+$/, "") + ".jpg";
}

export class UnsupportedImageError extends Error {}

export async function pickPhoto(): Promise<PickedFile | null> {
  try {
    return await readPhoto(ImagePicker.launchImageLibraryAsync);
  } catch (error) {
    if (Platform.OS !== "web") throw error;
    throw new UnsupportedImageError("a browser cannot read this image");
  }
}

export class CameraDeniedError extends Error {}

export async function pickCamera(): Promise<PickedFile | null> {
  const { granted } = await ImagePicker.requestCameraPermissionsAsync();
  if (!granted) throw new CameraDeniedError("camera permission denied");
  return await readPhoto(ImagePicker.launchCameraAsync);
}

type Launcher = (options: ImagePicker.ImagePickerOptions) => Promise<ImagePicker.ImagePickerResult>;

async function readPhoto(launch: Launcher): Promise<PickedFile | null> {
  const result = await launch({
    mediaTypes: ["images"],
    quality: 1,
    exif: false,
  });
  const asset = result.canceled ? null : result.assets[0];
  if (!asset) return null;

  const context = ImageManipulator.ImageManipulator.manipulate(asset.uri);
  const size = targetSize(asset.width, asset.height);
  if (size) context.resize(size);
  const rendered = await context.renderAsync();
  const saved = await rendered.saveAsync({
    format: ImageManipulator.SaveFormat.JPEG,
    compress: COMPRESS_QUALITY,
  });

  return {
    uri: saved.uri,
    name: asJpegName(asset.fileName ?? nameFromUri(asset.uri, "photo")),
    mimeType: "image/jpeg",
  };
}

const TYPE_BY_EXTENSION: Record<string, string> = {
  jpg: "image/jpeg",
  jpeg: "image/jpeg",
  png: "image/png",
  webp: "image/webp",
  pdf: "application/pdf",
  docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  xlsx: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  txt: "text/plain",
  csv: "text/csv",
};

export const TRANSLATABLE_TYPES: readonly string[] = [
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  "application/pdf",
  "text/plain",
  "text/csv",
];

export function canBeTranslated(attachment: Pick<Attachment, "kind" | "content_type">): boolean {
  return attachment.kind === "file" && TRANSLATABLE_TYPES.includes(attachment.content_type);
}

export function declaredType(name: string, reported?: string | null): string {
  if (reported) return reported;
  const extension = name.split(".").pop()?.toLowerCase() ?? "";
  return TYPE_BY_EXTENSION[extension] ?? "application/octet-stream";
}

export async function pickDocument(): Promise<PickedFile | null> {
  const result = await DocumentPicker.getDocumentAsync({ copyToCacheDirectory: true });
  const asset = result.canceled ? null : result.assets[0];
  if (!asset) return null;

  const name = asset.name || nameFromUri(asset.uri, "file");
  return { uri: asset.uri, name, mimeType: declaredType(name, asset.mimeType) };
}

export type SharableAttachment = Pick<Attachment, "id" | "file_name" | "content_type">;

function cacheName(attachment: SharableAttachment): string {
  const cleaned = attachment.file_name.replace(/[^\p{L}\p{N}._-]/gu, "_").slice(-80);
  return `${attachment.id}-${cleaned || "file"}`;
}

export async function shareAttachment(attachment: SharableAttachment): Promise<void> {
  if (Platform.OS === "web") {
    await Linking.openURL(attachmentUrl(attachment.id));
    return;
  }

  const token = await getToken();
  const file = await File.downloadFileAsync(
    attachmentUrl(attachment.id),
    new File(Paths.cache, cacheName(attachment)),
    { headers: token ? { Authorization: `Bearer ${token}` } : {}, idempotent: true },
  );
  await Sharing.shareAsync(file.uri, { mimeType: attachment.content_type });
}

export async function requestDocumentTranslation(id: string): Promise<DocumentTranslation> {
  return await apiFetch<DocumentTranslation>(`/attachments/${id}/translate`, { method: "POST" });
}

export async function shareTranslation(
  attachment: SharableAttachment & { translation?: DocumentTranslation | null },
): Promise<void> {
  const translation = attachment.translation;
  const url = `${attachmentUrl(attachment.id)}/translated`;
  if (Platform.OS === "web") {
    await Linking.openURL(url);
    return;
  }

  const token = await getToken();
  const file = await File.downloadFileAsync(
    url,
    new File(Paths.cache, cacheName({ ...attachment, file_name: translationName(attachment) })),
    { headers: token ? { Authorization: `Bearer ${token}` } : {}, idempotent: true },
  );
  await Sharing.shareAsync(file.uri, {
    mimeType: translation?.content_type ?? attachment.content_type,
  });
}

function translationName(
  attachment: SharableAttachment & { translation?: DocumentTranslation | null },
): string {
  return attachment.translation?.file_name ?? attachment.file_name;
}

async function bodyOf(uri: string): Promise<Blob> {
  const response = await fetch(uri);
  return await response.blob();
}

export interface UploadOptions {
  onProgress?: (fraction: number) => void;
  signal?: AbortSignal;
  durationMs?: number;
}

export async function uploadAttachment(
  file: PickedFile,
  { onProgress, signal, durationMs }: UploadOptions = {},
): Promise<Attachment> {
  const cancelled = () => new ApiError(0, "cancelled", "upload cancelled");
  const body = await bodyOf(file.uri);
  if (signal?.aborted) throw cancelled();
  if (body.size > MAX_UPLOAD_BYTES) {
    throw new ApiError(413, "file_too_large", "that file is too big");
  }
  const token = await getToken();
  if (signal?.aborted) throw cancelled();

  return await new Promise<Attachment>((resolve, reject) => {
    const request = new XMLHttpRequest();
    request.open("POST", `${API_URL}/attachments`);
    request.setRequestHeader("Content-Type", file.mimeType);
    request.setRequestHeader("X-File-Name", encodeURIComponent(file.name));
    if (durationMs !== undefined) {
      request.setRequestHeader("X-Audio-Duration-Ms", String(Math.round(durationMs)));
    }
    if (token) request.setRequestHeader("Authorization", `Bearer ${token}`);

    if (onProgress) {
      request.upload.onprogress = (event) => {
        if (event.lengthComputable) onProgress(event.loaded / event.total);
      };
    }

    const fail = () => reject(new ApiError(0, "network", "network request failed"));
    request.onerror = fail;
    request.ontimeout = fail;
    request.onabort = () => reject(cancelled());

    request.onload = () => {
      const parsed = parseBody(request.responseText);
      if (request.status >= 200 && request.status < 300) {
        resolve(parsed as Attachment);
        return;
      }
      const error = (parsed as { error?: { code?: string; message?: string } })?.error ?? {};
      reject(new ApiError(request.status, error.code ?? "error", error.message ?? "Upload failed"));
    };

    signal?.addEventListener("abort", () => request.abort());
    request.send(body);
  });
}

function parseBody(text: string): unknown {
  try {
    return JSON.parse(text);
  } catch {
    return null;
  }
}
