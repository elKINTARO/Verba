export type ThemeColors = {
  accent: string;
  accentPressed: string;
  accentSoft: string;
  text: string;
  textSecondary: string;
  textMuted: string;
  onAccent: string;
  bubbleOwn: string;
  onBubbleOwn: string;
  bubbleOwnGlow: string;
  bubbleOther: string;
  bubbleOtherBorder: string;
  chip: string;
  micHalo: string;
  screen: string;
  surface: string;
  field: string;
  border: string;
  hairline: string;
  ring: string;
  avatarBg: string;
  avatarText: string;
  toneSand: string;
  toneSandText: string;
  toneNavy: string;
  toneNavyText: string;
  danger: string;
  dangerFill: string;
  dangerSoft: string;
  onDanger: string;
  switchOn: string;
  switchOff: string;
  switchKnob: string;
  logoMid: string;
  logoSky: string;
  lensSkyLight: string;
  lensSky: string;
  lensSandLight: string;
  lensSand: string;
  onLens: string;
  ownChip: string;
  online: string;
  stripFrom: string;
  stripTo: string;
  stripText: string;
  unreadFrom: string;
  unreadTo: string;
  inverseSurface: string;
  onInverseSurface: string;
  // Where the primary button's gradient starts; it ends on the accent.
  accentFrom: string;
  // The two soft lights behind the sign-up screens: sky in the top corner,
  // sand in the bottom one.
  backdropSky: string;
  backdropSand: string;
  // The wash across a chosen row, sky fading towards the end edge.
  selectFrom: string;
  selectTo: string;
  // A tappable word in running text, such as "Change number".
  link: string;
};

export const lightColors: ThemeColors = {
  accent: "#181A35",
  accentPressed: "#2A2E58",
  accentSoft: "rgba(161, 202, 237, 0.30)",

  text: "#181A35",
  textSecondary: "#4A4F66",
  textMuted: "#5C6275",
  onAccent: "#FFFFFF",
  bubbleOwn: "#181A35",
  onBubbleOwn: "#FFFFFF",
  bubbleOwnGlow: "rgba(161, 202, 237, 0.34)",
  bubbleOther: "#FFFFFF",
  bubbleOtherBorder: "rgba(24, 26, 53, 0.06)",
  chip: "#E3F0FA",
  micHalo: "rgba(161, 202, 237, 0.45)",

  screen: "#F9F8F5",
  surface: "#FFFFFF",
  field: "#F1EEE7",
  border: "#E3DFD6",
  hairline: "rgba(24, 26, 53, 0.07)",
  ring: "#C9C5BA",

  avatarBg: "#D3E5F5",
  avatarText: "#181A35",
  toneSand: "#DCD6C9",
  toneSandText: "#181A35",
  toneNavy: "#181A35",
  toneNavyText: "#FFFFFF",

  danger: "#A3342B",
  dangerFill: "#B3392F",
  dangerSoft: "rgba(163, 52, 43, 0.12)",
  onDanger: "#FFFFFF",

  switchOn: "#181A35",
  switchOff: "#DCD6C9",
  switchKnob: "#FFFFFF",
  logoMid: "#DCD6C9",
  logoSky: "#A1CAED",
  lensSkyLight: "#CFE5F7",
  lensSky: "#A1CAED",
  lensSandLight: "#F1EDE4",
  lensSand: "#DCD6C9",
  onLens: "#181A35",
  online: "#1F8A5F",
  ownChip: "rgba(255, 255, 255, 0.14)",
  stripFrom: "#E3F0FA",
  stripTo: "#F3F0E9",
  stripText: "#4A4F66",
  unreadFrom: "rgba(161, 202, 237, 0.38)",
  unreadTo: "rgba(161, 202, 237, 0)",

  inverseSurface: "#181A35",
  onInverseSurface: "#F1EEE7",
  accentFrom: "#272B58",
  backdropSky: "rgba(161, 202, 237, 0.38)",
  backdropSand: "rgba(220, 214, 201, 0.6)",
  selectFrom: "rgba(161, 202, 237, 0.5)",
  selectTo: "rgba(161, 202, 237, 0.14)",
  link: "#2F6798",
};

export const darkColors: ThemeColors = {
  accent: "#A1CAED",
  accentPressed: "#8DB9E2",
  accentSoft: "rgba(161, 202, 237, 0.18)",

  text: "#F1EEE7",
  textSecondary: "#C9C5BA",
  textMuted: "#A9AECB",
  onAccent: "#181A35",
  bubbleOwn: "#A1CAED",
  onBubbleOwn: "#181A35",
  bubbleOwnGlow: "rgba(255, 255, 255, 0.45)",
  bubbleOther: "#262B58",
  bubbleOtherBorder: "rgba(255, 255, 255, 0.07)",
  chip: "rgba(161, 202, 237, 0.20)",
  micHalo: "rgba(161, 202, 237, 0.40)",

  screen: "#0F1128",
  surface: "#181A35",
  field: "#20244A",
  border: "#2C3050",
  hairline: "rgba(255, 255, 255, 0.07)",
  ring: "#A1CAED",

  avatarBg: "#20244A",
  avatarText: "#D3E5F5",
  toneSand: "#3A3D5A",
  toneSandText: "#F1EEE7",
  toneNavy: "#A1CAED",
  toneNavyText: "#181A35",

  danger: "#E58B83",
  dangerFill: "#B3392F",
  dangerSoft: "rgba(229, 139, 131, 0.18)",
  onDanger: "#FFFFFF",

  switchOn: "#A1CAED",
  switchOff: "#2C3050",
  switchKnob: "#F1EEE7",
  logoMid: "#DCD6C9",
  logoSky: "#A1CAED",
  lensSkyLight: "#CFE5F7",
  lensSky: "#A1CAED",
  lensSandLight: "#F1EDE4",
  lensSand: "#DCD6C9",
  onLens: "#181A35",
  online: "#3DBA85",
  ownChip: "rgba(24, 26, 53, 0.12)",
  stripFrom: "#1E2250",
  stripTo: "#262B58",
  stripText: "#C4C9DD",
  unreadFrom: "rgba(161, 202, 237, 0.22)",
  unreadTo: "rgba(161, 202, 237, 0)",

  inverseSurface: "#F1EEE7",
  onInverseSurface: "#181A35",
  accentFrom: "#CFE5F7",
  backdropSky: "rgba(161, 202, 237, 0.16)",
  backdropSand: "rgba(220, 214, 201, 0.10)",
  selectFrom: "rgba(161, 202, 237, 0.30)",
  selectTo: "rgba(161, 202, 237, 0.08)",
  link: "#A1CAED",
};

// From this width the app uses its desktop layout: a side rail instead of the
// bottom tabs, and the chat list with the open conversation beside it.
export const breakpoints = { wide: 840, roomy: 1280 } as const;

export const attachTiles = {
  light: {
    file: { bg: "#D3E5F5", icon: "#181A35" },
    gallery: { bg: "#E9E4D8", icon: "#181A35" },
    camera: { bg: "#181A35", icon: "#FFFFFF" },
  },
  dark: {
    file: { bg: "rgba(161, 202, 237, 0.22)", icon: "#D3E5F5" },
    gallery: { bg: "rgba(220, 214, 201, 0.18)", icon: "#F1EEE7" },
    camera: { bg: "#A1CAED", icon: "#181A35" },
  },
} as const;

export type AttachTile = keyof (typeof attachTiles)["light"];

export const viewer = {
  backdrop: "#000000",
  onBackdrop: "#FFFFFF",
  scrim: "rgba(0, 0, 0, 0.45)",
} as const;

export const bubble = {
  radius: 20,
  tail: 4,
  hairline: 2,
  paddingX: 16,
  paddingY: 12,
  line: 24,
} as const;

export const pill = {
  radius: 12,
  paddingX: 12,
  paddingY: 4,
} as const;

export const overlay = {
  sheet: "rgba(15, 17, 40, 0.45)",
  menu: "rgba(15, 17, 40, 0.55)",
  onPhoto: "rgba(255, 255, 255, 0.18)",
} as const;

export const radius = {
  field: 12,
  card: 18,
  hero: 21,
  tile: 12,
  sheet: 28,
  check: 6,
  chip: 8,
  button: 999,
  logo: 24,
  pill: 999,
  entry: 18,
  option: 22,
  optionTile: 16,
} as const;

export const font = {
  regular: "Manrope_400Regular",
  bold: "Manrope_700Bold",
  extraBold: "Manrope_800ExtraBold",
} as const;

export const spacing = {
  xs: 4,
  sm: 8,
  md: 16,
  lg: 24,
  xl: 32,
  xxl: 48,
} as const;

export const tile = {
  hero: 64,
  heroIcon: 30,
  row: 40,
  rowIcon: 20,
  flatRow: 46,
  flatRowIcon: 24,
} as const;

export const stepDots = {
  size: 6,
  active: 22,
  gap: 6,
} as const;

export const toggle = {
  width: 54,
  height: 32,
  knob: 28,
  inset: 2,
} as const;

export const avatar = {
  compact: 40,
  row: 44,
  chat: 62,
  profile: 96,
  hero: 112,
} as const;

export const type = {
  micro: 12,
  caption: 13,
  small: 15,
  body: 16,
  entry: 21,
  screen: 26,
  display: 32,
  hero: 36,
} as const;

export const control = {
  height: 44,
  tall: 56,
  button: 56,
  entry: 58,
  codeCell: 64,
  check: 26,
  field: 46,
  composer: 42,
  mark: 22,
  dot: 15,
  badge: 24,
  chatRow: 85,
  filterWidth: 68,
  newChat: 48,
  chip: 34,
  handleWidth: 40,
  handleHeight: 4,
} as const;

export const layout = {
  gutter: 20,
  screenTop: 56,
  safeGap: 12,
  rowVertical: 10,
  cardRow: 14,
  headerBar: 56,
} as const;

// The welcome screen is night navy in both themes: the one place the app opens
// on its own colours before anyone has chosen light or dark.
export const welcome = {
  background: "#181A35",
  fadeFrom: "rgba(24, 26, 53, 0)",
  railTop: "#1F2347",
  railGlow: "rgba(161, 202, 237, 0.22)",
  text: "#FFFFFF",
  soft: "#DCD6C9",
  muted: "#C9C5BA",
  sky: "#A1CAED",
  sand: "#DCD6C9",
  glass: "rgba(255, 255, 255, 0.12)",
  glassBorder: "rgba(255, 255, 255, 0.22)",
  ownFrom: "#FFFFFF",
  ownTo: "#DCEBF8",
  ownText: "#181A35",
  ownSoft: "#3A4566",
} as const;
