import { Dimensions, type View } from "react-native";

import type { BubbleRect } from "@/components/MessageActions";
import { mirrorX } from "@/services/layoutDirection";

export function measureInWindow(
  node: View | null,
  then: (rect: BubbleRect | null) => void,
): void {
  if (!node?.measureInWindow) {
    then(null);
    return;
  }
  node.measureInWindow((x, y, width, height) =>
    then(
      width > 0 || height > 0
        ? { x: mirrorX(x, width, Dimensions.get("window").width), y, width, height }
        : null,
    ),
  );
}
