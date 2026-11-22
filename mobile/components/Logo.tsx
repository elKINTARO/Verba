import Svg, { ClipPath, Defs, G, LinearGradient, Path, Stop } from "react-native-svg";

import { welcome } from "@/constants/theme";
import { useTheme } from "@/hooks/useTheme";

const SIZE = 88;
export const BRAND = "Verba";

// Two speech bubbles, one per language, overlap diagonally. The overlap is
// where the translation happens, and it carries the letter V.
const BUBBLE_SKY =
  "M15 8H29A11 11 0 0 1 40 19V27A11 11 0 0 1 29 38H18L8 49V37.3A11 11 0 0 1 4 27V19A11 11 0 0 1 15 8Z";
const BUBBLE_SAND =
  "M49 56H35A11 11 0 0 1 24 45V37A11 11 0 0 1 35 26H46L56 15V26.7A11 11 0 0 1 60 37V45A11 11 0 0 1 49 56Z";
const LETTER_V = "M28.5 29.5L32 35L35.5 29.5";

// "night" is the logo on the always-navy welcome screen: a white overlap with a
// navy V, the theme's own pair would vanish into the background in light mode.
export function Logo({ size = SIZE, night = false }: { size?: number; night?: boolean }) {
  const { colors } = useTheme();
  const overlap = night ? welcome.text : colors.inverseSurface;
  const letter = night ? welcome.background : colors.onInverseSurface;
  return (
    <Svg
      testID="app-logo"
      width={size}
      height={size}
      viewBox="0 0 64 64"
      accessibilityLabel={BRAND}
      style={{ alignSelf: "center" }}
    >
      <Defs>
        <LinearGradient id="verba-sky" x1="0" y1="0" x2="1" y2="1">
          <Stop offset="0" stopColor={colors.lensSkyLight} />
          <Stop offset="1" stopColor={colors.lensSky} />
        </LinearGradient>
        <LinearGradient id="verba-sand" x1="0" y1="0" x2="1" y2="1">
          <Stop offset="0" stopColor={colors.lensSandLight} />
          <Stop offset="1" stopColor={colors.lensSand} />
        </LinearGradient>
        <ClipPath id="verba-clip">
          <Path d={BUBBLE_SKY} />
        </ClipPath>
      </Defs>
      <Path d={BUBBLE_SKY} fill="url(#verba-sky)" />
      <Path d={BUBBLE_SAND} fill="url(#verba-sand)" />
      <G clipPath="url(#verba-clip)">
        <Path d={BUBBLE_SAND} fill={overlap} />
      </G>
      <Path
        d={LETTER_V}
        fill="none"
        stroke={letter}
        strokeWidth={2.6}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </Svg>
  );
}
