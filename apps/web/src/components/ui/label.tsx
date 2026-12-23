import { cn } from "cn";
import type { ComponentProps } from "react";

export function Label({ className, ...props }: ComponentProps<"label">) {
  return (
    // Whoever uses it says which control it belongs to.
    // eslint-disable-next-line jsx-a11y/label-has-associated-control
    <label
      className={cn(
        "flex items-center gap-2 text-sm leading-none font-medium select-none",
        className,
      )}
      {...props}
    />
  );
}
