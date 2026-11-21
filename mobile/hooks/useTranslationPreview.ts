import { useEffect, useState } from "react";

import { useDebounced } from "@/hooks/useSearch";
import { apiFetch } from "@/services/api";

export type TranslationPreview = {
  target_lang: string | null;
  translated_text: string | null;
};

// Long enough that a word in progress is not sent, short enough that the
// preview arrives while the person is still looking at what they wrote.
export const PREVIEW_PAUSE_MS = 600;
const MIN_CHARS = 2;

type Shown = { draft: string; targetLang: string; text: string };

export type PreviewState =
  | { state: "ready"; targetLang: string; text: string }
  // The words changed since the last preview: a new one is on its way.
  | { state: "pending"; targetLang: string };

// What the partner in a direct chat will read for the draft. The server builds it
// from the same request the message is translated with once sent, so sending
// reuses it from the cache instead of paying twice.
//
// Plain state rather than React Query: the composer renders in places with no
// query client, and a preview is throwaway, there is nothing to share or refetch.
export function useTranslationPreview(chatId: string | undefined, draft: string) {
  const live = draft.trim();
  const settled = useDebounced(live, PREVIEW_PAUSE_MS);
  const [shown, setShown] = useState<Shown | null>(null);
  // The language the last preview came in. While it is known the strip stays up
  // as the person keeps typing, showing that a new translation is coming, rather
  // than vanishing and coming back. A reply with nothing to preview clears it.
  const [knownLang, setKnownLang] = useState<string | null>(null);

  useEffect(() => {
    if (!chatId || settled.length < MIN_CHARS) return;
    let cancelled = false;
    apiFetch<TranslationPreview>(`/chats/${chatId}/translation-preview`, {
      method: "POST",
      body: { text: settled },
      auth: true,
    })
      .then((data) => {
        if (cancelled) return;
        const has = !!data.translated_text && !!data.target_lang;
        setShown(
          has ? { draft: settled, targetLang: data.target_lang!, text: data.translated_text! } : null,
        );
        setKnownLang(has ? data.target_lang : null);
      })
      .catch(() => {
        // A preview that failed is simply not shown; the message still sends.
        if (cancelled) return;
        setShown(null);
        setKnownLang(null);
      });
    return () => {
      cancelled = true;
    };
  }, [chatId, settled]);

  if (!chatId || live.length < MIN_CHARS) return null;
  if (shown && shown.draft === live) {
    return { state: "ready", targetLang: shown.targetLang, text: shown.text } as PreviewState;
  }
  // Never the old translation under new words: the reader would not get that text.
  if (knownLang) return { state: "pending", targetLang: knownLang } as PreviewState;
  return null;
}
