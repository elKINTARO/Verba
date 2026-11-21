import type { ComponentType } from "react";
import { StyleSheet } from "react-native";
import Svg, { Circle, Path, Rect } from "react-native-svg";

import {
  icons,
  type IconDefinition,
  type IconName,
  type IconPaint,
} from "@/constants/icons.generated";
import { useTheme } from "@/hooks/useTheme";
import { MIRROR_ICONS } from "@/services/layoutDirection";

type Props = {
  name: IconName;
  size?: number;
  color?: string;
  secondary?: string;
  mirror?: boolean;
  testID?: string;
};

const styles = StyleSheet.create({
  open: { overflow: "visible" },
  mirrored: { transform: [{ scaleX: -1 }] },
});

const POINTS_ONE_WAY: IconName[] = ["logout"];

const SHAPES: Record<string, ComponentType<Record<string, unknown>>> = {
  path: Path,
  circle: Circle,
  rect: Rect,
};

export function paintedNodes(drawing: IconDefinition, ink: string, accent: string) {
  const paint = (role: IconPaint | undefined) =>
    role === "ink" ? ink : role === "accent" ? accent : "none";

  return drawing.nodes.map((node) => ({
    tag: node.tag,
    props: { ...node.props, stroke: paint(node.stroke), fill: paint(node.fill) },
  }));
}

export function Icon({ name, size, color, secondary, mirror = false, testID }: Props) {
  const { colors } = useTheme();
  const drawing: IconDefinition = icons[name];
  const ink = color ?? colors.text;
  const width = size ?? drawing.width;
  const flipped = mirror || (MIRROR_ICONS && POINTS_ONE_WAY.includes(name));
  const height = (width * drawing.height) / drawing.width;

  return (
    <Svg
      width={width}
      height={height}
      viewBox={drawing.viewBox}
      color={ink}
      testID={testID ?? `svg-icon-${name}`}
      style={[styles.open, flipped && styles.mirrored]}
    >
      {paintedNodes(drawing, ink, secondary ?? ink).map((node, index) => {
        const Shape = SHAPES[node.tag];
        return <Shape key={index} {...node.props} />;
      })}
    </Svg>
  );
}
