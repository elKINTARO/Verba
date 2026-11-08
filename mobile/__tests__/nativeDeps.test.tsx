import { render } from "@testing-library/react-native";
import { LinearGradient } from "expo-linear-gradient";
import { View } from "react-native";
import { GestureHandlerRootView } from "react-native-gesture-handler";
import Animated from "react-native-reanimated";
import Svg, { Path } from "react-native-svg";

it("renders the native pieces the redesign leans on", async () => {
  const { getByTestId } = await render(
    <GestureHandlerRootView>
      <LinearGradient colors={["#ffffff", "#000000"]} testID="gradient" />
      <Svg width={24} height={24} testID="svg">
        <Path d="M0 0L24 24" />
      </Svg>
      <Animated.View testID="animated">
        <View />
      </Animated.View>
    </GestureHandlerRootView>,
  );

  expect(getByTestId("gradient")).toBeTruthy();
  expect(getByTestId("svg")).toBeTruthy();
  expect(getByTestId("animated")).toBeTruthy();
});
