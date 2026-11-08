import Svg, { Circle, Path } from "react-native-svg";

import { useTheme } from "@/hooks/useTheme";

const SIZE = 88;
const STROKE = 58;
export const BRAND = "Verba";

export function Logo({ size = SIZE }: { size?: number }) {
  const { colors } = useTheme();
  const stroke = { fill: "none", strokeWidth: STROKE, strokeLinecap: "round", strokeLinejoin: "round" } as const;
  return (
    <Svg
      testID="app-logo"
      width={size}
      height={size}
      viewBox="0 0 512 512"
      accessibilityLabel={BRAND}
      style={{ alignSelf: "center" }}
    >
      <Path
        d="M100 422 L104 280 C108 185 142 156 222 156 L395 156"
        stroke={colors.accent}
        {...stroke}
      />
      <Path
        d="M412 90 L408 232 C404 327 370 356 290 356 L117 356"
        stroke={colors.logoSky}
        {...stroke}
      />
      <Circle cx={200} cy={256} r={12} fill={colors.accent} />
      <Circle cx={256} cy={256} r={17} fill={colors.logoMid} />
      <Circle cx={312} cy={256} r={22} fill={colors.logoSky} />
    </Svg>
  );
}
