import { Toggle } from "@base-ui/react/toggle";
import { ToggleGroup } from "@base-ui/react/toggle-group";
import type { ReactNode } from "react";
import { segment, segments } from "@/components/ui/segments";

interface Props<T extends string> {
  label: string;
  value: T;
  options: { value: T; name: ReactNode }[];
  onChange: (value: T) => void;
}

/** One of a few. Tab comes to the group, the arrow keys go through it. */
export function Segmented<T extends string>({ label, value, options, onChange }: Props<T>) {
  return (
    <ToggleGroup
      aria-label={label}
      value={[value]}
      // Pressing the one that is on would turn it off, but one of them always is.
      onValueChange={([next]) => next && onChange(next)}
      className={segments}
    >
      {options.map((option) => (
        <Toggle key={option.value} value={option.value} className={segment}>
          {option.name}
        </Toggle>
      ))}
    </ToggleGroup>
  );
}
