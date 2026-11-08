import { Linking, StyleSheet, Text } from "react-native";

const LINK = /\b(?:https?:\/\/|www\.)[^\s<>"']+/gi;
const TRAILING = /[.,!?;:)\]}'"»]+$/;

export type TextPart = { text: string; url?: string };

export function linkParts(text: string): TextPart[] {
  const parts: TextPart[] = [];
  let from = 0;
  for (const match of text.matchAll(LINK)) {
    const found = match[0].replace(TRAILING, "");
    const at = match.index ?? 0;
    if (!found.includes(".")) continue;
    if (at > from) parts.push({ text: text.slice(from, at) });
    const url = /^https?:\/\//i.test(found) ? found : `https://${found}`;
    parts.push({ text: found, url });
    from = at + found.length;
  }
  if (from < text.length) parts.push({ text: text.slice(from) });
  return parts;
}

export function Linkified({ text, onLongPress }: { text: string; onLongPress?: () => void }) {
  return (
    <>
      {linkParts(text).map((part, index) =>
        part.url ? (
          <Text
            key={index}
            testID="message-link"
            accessibilityRole="link"
            style={styles.link}
            onPress={() => void Linking.openURL(part.url!).catch(() => {})}
            onLongPress={onLongPress}
          >
            {part.text}
          </Text>
        ) : (
          part.text
        ),
      )}
    </>
  );
}

const styles = StyleSheet.create({
  link: { textDecorationLine: "underline" },
});
