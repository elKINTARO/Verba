const INVISIBLE_RANGES: [number, number][] = [
  [0x00ad, 0x00ad],
  [0x200b, 0x200f],
  [0x2028, 0x2029],
  [0x202a, 0x202e],
  [0x2060, 0x2064],
  [0xfeff, 0xfeff],
];

export function hasVisibleContent(text: string): boolean {
  for (const character of text) {
    if (/\s/.test(character)) continue;
    const code = character.codePointAt(0) ?? 0;
    if (INVISIBLE_RANGES.some(([low, high]) => code >= low && code <= high)) continue;
    return true;
  }
  return false;
}
