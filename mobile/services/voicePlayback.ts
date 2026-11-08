import { Directory, File, Paths } from "expo-file-system";
import { Platform } from "react-native";

import { attachmentUrl } from "@/services/attachments";
import { COOKIE_SESSION, getToken } from "@/services/token";

export interface PlayableVoice {
  id: string;
  content_type: string;
}

let playing: { id: string; stop: () => void } | null = null;

export function claimPlayback(id: string, stop: () => void): void {
  if (playing && playing.id !== id) playing.stop();
  playing = { id, stop };
}

export function releasePlayback(id: string): void {
  if (playing?.id === id) playing = null;
}

function cacheDirectory(): Directory {
  return new Directory(Paths.cache, "voice");
}

function cacheName(voice: PlayableVoice): string {
  return `${voice.id}${voice.content_type === "audio/webm" ? ".webm" : ".m4a"}`;
}

let generation = 0;

const webBlobs = new Map<string, string>();

async function webSource(voice: PlayableVoice): Promise<string> {
  if (COOKIE_SESSION) return attachmentUrl(voice.id);
  const known = webBlobs.get(voice.id);
  if (known) return known;
  const mine = generation;
  const token = await getToken();
  const response = await fetch(attachmentUrl(voice.id), {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!response.ok) throw new Error(`voice fetch refused with ${response.status}`);
  const bytes = await response.arrayBuffer();
  if (mine !== generation) throw new Error("voice cache was cleared");
  const url = URL.createObjectURL(new Blob([bytes], { type: voice.content_type }));
  webBlobs.set(voice.id, url);
  return url;
}

const downloads = new Map<string, Promise<string>>();
async function download(voice: PlayableVoice): Promise<string> {
  const directory = cacheDirectory();
  const file = new File(directory, cacheName(voice));
  if (file.exists) return file.uri;

  const mine = generation;
  directory.create({ intermediates: true, idempotent: true });
  const partial = new File(directory, `${cacheName(voice)}.part`);
  const token = await getToken();
  try {
    await File.downloadFileAsync(attachmentUrl(voice.id), partial, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      idempotent: true,
    });
    if (mine !== generation) throw new Error("voice cache was cleared");
    await partial.move(file);
    return file.uri;
  } catch (error) {
    try {
      partial.delete();
    } catch {}
    throw error;
  }
}

export async function fetchVoice(voice: PlayableVoice): Promise<string> {
  if (Platform.OS === "web") return await webSource(voice);

  const running = downloads.get(voice.id);
  if (running) return running;
  const started = download(voice).finally(() => downloads.delete(voice.id));
  downloads.set(voice.id, started);
  return started;
}

export function forgetVoiceCache(): void {
  generation += 1;
  downloads.clear();
  playing?.stop();
  playing = null;
  webBlobs.forEach((url) => URL.revokeObjectURL(url));
  webBlobs.clear();
  try {
    const directory = cacheDirectory();
    if (directory.exists) directory.delete();
  } catch {}
}
