import { Toggle } from "@base-ui/react/toggle";
import { ToggleGroup } from "@base-ui/react/toggle-group";
import type { ReactNode } from "react";

interface Props<T extends string> {
  label: string;
  value: T;
  options: { value: T; name: ReactNode }[];
  onChange: (value: T) => void;
}

/** One of a few. Tab comes to the group, the arrow keys go through it. What has no room scrolls. */
export function Segmented<T extends string>({ label, value, options, onChange }: Props<T>) {
  return (
    <ToggleGroup
      aria-label={label}
      value={[value]}
      // Pressing the one that is on would turn it off, but one of them always is.
      onValueChange={([next]) => next && onChange(next)}
      className="flex w-fit max-w-full overflow-x-auto rounded-lg bg-secondary p-1 sm:gap-1"
    >
      {options.map((option) => (
        <Toggle
          key={option.value}
          value={option.value}
          className="flex h-8 shrink-0 items-center gap-1 rounded-md px-1.5 text-sm font-medium whitespace-nowrap text-muted-foreground outline-none hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50 aria-pressed:bg-card aria-pressed:text-foreground aria-pressed:shadow-sm sm:px-2.5 dark:aria-pressed:bg-input/40"
        >
          {option.name}
        </Toggle>
      ))}
    </ToggleGroup>
  );
}
