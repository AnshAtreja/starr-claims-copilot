import type { ComponentProps } from "react";
import { Button } from "@/components/ui/button";
import { Tooltip } from "@/components/ui/tooltip";

type Props = Omit<ComponentProps<typeof Button>, "aria-label"> & { label: string };

/** A button that is only an icon: its label shows beside it on hover, and is read out. */
export function IconButton({ label, variant = "ghost", size = "icon-sm", ...props }: Props) {
  return (
    <Tooltip says={label}>
      <Button variant={variant} size={size} aria-label={label} {...props} />
    </Tooltip>
  );
}
