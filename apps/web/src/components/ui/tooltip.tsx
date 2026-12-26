import { Tooltip as TooltipPrimitive } from "@base-ui/react/tooltip";
import type { ReactElement, ReactNode } from "react";

const WAIT_MS = 300; // so that a pointer on its way elsewhere brings nothing up

/** Says what a control is or does while the pointer or the focus is on it. A screen reader does not
 * read it out, so a control without words also needs a label (`IconButton` has both). */
export function Tooltip({ says, children }: { says: ReactNode; children: ReactElement }) {
  return (
    <TooltipPrimitive.Root>
      <TooltipPrimitive.Trigger delay={WAIT_MS} render={children} />
      <TooltipPrimitive.Portal>
        <TooltipPrimitive.Positioner sideOffset={6} collisionPadding={8} className="z-50">
          <TooltipPrimitive.Popup className="max-w-64 rounded-md bg-primary px-2.5 py-1.5 text-xs font-medium text-primary-foreground transition-opacity duration-150 data-ending-style:opacity-0 data-starting-style:opacity-0">
            {says}
          </TooltipPrimitive.Popup>
        </TooltipPrimitive.Positioner>
      </TooltipPrimitive.Portal>
    </TooltipPrimitive.Root>
  );
}
