import { Collapsible as CollapsiblePrimitive } from "@base-ui/react/collapsible";
import { cn } from "cn";
import type { ReactNode } from "react";

interface Props {
  isOpen: boolean;
  className?: string; // where its lower edge is, and how high it may become
  children: ReactNode;
}

/** Slides up from behind its lower edge, over what is there, and back down. It is never see-through
 * and takes no room on the page, so nothing else moves. While it closes it can no longer be used. */
export function Drawer({ isOpen, className, children }: Props) {
  return (
    <CollapsiblePrimitive.Root
      open={isOpen}
      // Cut off at the lower edge only: the shadow stays on the other sides.
      className={cn("absolute z-10 flex flex-col [clip-path:inset(-2rem_-2rem_0)]", className)}
    >
      <CollapsiblePrimitive.Panel
        inert={!isOpen}
        className="flex min-h-0 flex-col transition-[translate] duration-250 ease-out data-ending-style:translate-y-full data-starting-style:translate-y-full"
      >
        {children}
      </CollapsiblePrimitive.Panel>
    </CollapsiblePrimitive.Root>
  );
}
