import React, { createContext, useContext, useEffect, useMemo, useState } from "react";
import { useColorScheme } from "react-native";

import { darkColors, lightColors, type ThemeColors } from "@/constants/theme";
import {
  getThemePreference,
  setThemePreference,
  type ThemePreference,
} from "@/services/themePref";

type Scheme = "light" | "dark";

type ThemeContextValue = {
  colors: ThemeColors;
  scheme: Scheme;
  preference: ThemePreference;
  setPreference: (pref: ThemePreference) => void;
};

const ThemeContext = createContext<ThemeContextValue>({
  colors: lightColors,
  scheme: "light",
  preference: "system",
  setPreference: () => {},
});

export function ThemeProvider({ children }: { children: React.ReactNode }) {
  const system = useColorScheme();
  const [preference, setPref] = useState<ThemePreference>("system");

  useEffect(() => {
    let cancelled = false;
    getThemePreference().then((p) => {
      if (!cancelled) setPref(p);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  const setPreference = (pref: ThemePreference) => {
    setPref(pref);
    void setThemePreference(pref);
  };

  const systemScheme: Scheme = system === "dark" ? "dark" : "light";
  const scheme: Scheme = preference === "system" ? systemScheme : preference;
  const value = useMemo<ThemeContextValue>(
    () => ({
      colors: scheme === "dark" ? darkColors : lightColors,
      scheme,
      preference,
      setPreference,
    }),
    [scheme, preference],
  );

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useTheme(): ThemeContextValue {
  return useContext(ThemeContext);
}

export function useThemedStyles<T>(factory: (colors: ThemeColors) => T): T {
  const { colors } = useTheme();
  return useMemo(() => factory(colors), [colors]);
}
