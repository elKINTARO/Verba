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
  danger: string;
  dangerFill: string;
  dangerSoft: string;
  onDanger: string;
  switchOn: string;
  switchOff: string;
  switchKnob: string;
  logoMid: string;
  logoSky: string;
  inverseSurface: string;
  onInverseSurface: string;
};

export const lightColors: ThemeColors = {
  accent: "#12284A",
  accentPressed: "#1C3A66",
  accentSoft: "rgba(79, 143, 208, 0.13)",

  text: "#0C1320",
  textSecondary: "#5C6A80",
  textMuted: "#8A94A6",
  onAccent: "#FFFFFF",
  bubbleOwn: "#D9E8F8",
  onBubbleOwn: "#12284A",
  bubbleOther: "#FFFFFF",
  bubbleOtherBorder: "rgba(20, 40, 80, 0.07)",
  chip: "rgba(79, 143, 208, 0.14)",
  micHalo: "rgba(79, 143, 208, 0.30)",

  screen: "#FFFFFF",
  surface: "#F1F4F9",
  field: "#F1F4F9",
  border: "#DCE3EC",
  hairline: "rgba(20, 40, 80, 0.06)",
  ring: "#CFD6DE",

  avatarBg: "#DCEBF9",
  avatarText: "#12284A",

  danger: "#B9554E",
  dangerFill: "#D64545",
  dangerSoft: "rgba(214, 69, 69, 0.13)",
  onDanger: "#FFFFFF",

  switchOn: "#34A870",
  switchOff: "#DCE3EC",
  switchKnob: "#FFFFFF",
  logoMid: "#40699E",
  logoSky: "#6EAAE1",

  inverseSurface: "#0C1320",
  onInverseSurface: "#F1F4F9",

};

export const darkColors: ThemeColors = {
  accent: "#BFD9F3",
  accentPressed: "#A6C8EC",
  accentSoft: "rgba(79, 143, 208, 0.24)",

  text: "#E6EAEE",
  textSecondary: "#A1A7AD",
  textMuted: "#878C90",
  onAccent: "#151A1F",
  bubbleOwn: "#3E4D5D",
  onBubbleOwn: "#BFD9F3",
  bubbleOther: "#151A1F",
  bubbleOtherBorder: "rgba(255, 255, 255, 0.07)",
  chip: "rgba(79, 143, 208, 0.22)",
  micHalo: "rgba(79, 143, 208, 0.40)",

  screen: "#151A1F",
  surface: "#20272D",
  field: "#20272D",
  border: "#2E373F",
  hairline: "rgba(255, 255, 255, 0.07)",
  ring: "#CFD6DE",

  avatarBg: "#1D2A38",
  avatarText: "#BFD9F3",

  danger: "#E0837C",
  dangerFill: "#C4544C",
  dangerSoft: "rgba(214, 69, 69, 0.24)",
  onDanger: "#FFFFFF",

  switchOn: "#34A870",
  switchOff: "#2E373F",
  switchKnob: "#D2D9DE",
  logoMid: "#AECFEE",
  logoSky: "#6EAAE1",

  inverseSurface: "#E6EAEE",
  onInverseSurface: "#151A1F",

};


export const attachTiles = {
  light: {
    file: { bg: "#E6ECF5", icon: "#3C5A8A" },
    gallery: { bg: "#E4EFFD", icon: "#2B7CD3" },
    camera: { bg: "#DDF1F8", icon: "#2A9BC4" },
  },
  dark: {
    file: { bg: "rgba(92, 106, 128, 0.26)", icon: "#A9BEDC" },
    gallery: { bg: "rgba(43, 124, 211, 0.20)", icon: "#7FB4F0" },
    camera: { bg: "rgba(42, 155, 196, 0.22)", icon: "#7CCBE6" },
  },
} as const;

export type AttachTile = keyof (typeof attachTiles)["light"];

export const viewer = {
  backdrop: "#000000",
  onBackdrop: "#FFFFFF",
  scrim: "rgba(0, 0, 0, 0.45)",
} as const;

export const bubble = {
  radius: 17,
  tail: 5,
  hairline: 2,
  paddingX: 14,
  paddingY: 10,
  line: 21,
} as const;

export const pill = {
  radius: 12,
  paddingX: 12,
  paddingY: 4,
} as const;

export const overlay = {
  sheet: "rgba(0, 0, 0, 0.35)",
  menu: "rgba(0, 0, 0, 0.45)",
  onPhoto: "rgba(255, 255, 255, 0.18)",
} as const;

export const radius = {
  field: 12,
  card: 18,
  hero: 21,
  tile: 12,
  sheet: 28,
  check: 6,
  button: 999,
  logo: 24,
  pill: 999,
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
  active: 20,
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
} as const;

export const type = {
  micro: 12,
  caption: 13,
  small: 15,
  body: 16,
  entry: 21,
  screen: 26,
} as const;

export const control = {
  height: 44,
  tall: 56,
  button: 50,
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
