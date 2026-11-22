import { RadioRow } from "@/components/RadioRow";
import { SettingsGroup } from "@/components/SettingsGroup";
import { useT } from "@/i18n/useT";
import type { Gender } from "@/types/user";

// Each choice shows what it does to a translation, so the question reads as a
// matter of grammar rather than a form asking for something personal.
const OPTIONS = [
  { value: "male", label: "gender_male", hint: "gender_male_hint" },
  { value: "female", label: "gender_female", hint: "gender_female_hint" },
  { value: "unspecified", label: "gender_unspecified", hint: "gender_unspecified_hint" },
] as const satisfies readonly { value: Gender; label: string; hint: string }[];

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
          hint={t(option.hint)}
          selected={option.value === value}
          onPress={() => {
            if (!disabled) onChange(option.value);
          }}
        />
      ))}
    </SettingsGroup>
  );
}
