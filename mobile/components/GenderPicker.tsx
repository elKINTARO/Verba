import { RadioRow } from "@/components/RadioRow";
import { SettingsGroup } from "@/components/SettingsGroup";
import { useT } from "@/i18n/useT";
import type { Gender } from "@/types/user";

const OPTIONS: { value: Gender; label: "gender_male" | "gender_female" | "gender_unspecified" }[] = [
  { value: "male", label: "gender_male" },
  { value: "female", label: "gender_female" },
  { value: "unspecified", label: "gender_unspecified" },
];

export function GenderPicker({
  value,
  onChange,
  disabled = false,
}: {
  value: Gender | null | undefined;
  onChange: (gender: Gender) => void;
  disabled?: boolean;
}) {
  const t = useT();
  return (
    <SettingsGroup>
      {OPTIONS.map((option) => (
        <RadioRow
          key={option.value}
          testID={`gender-${option.value}`}
          label={t(option.label)}
          selected={option.value === value}
          onPress={() => {
            if (!disabled) onChange(option.value);
          }}
        />
      ))}
    </SettingsGroup>
  );
}
