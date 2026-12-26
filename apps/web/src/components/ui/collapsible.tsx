import { Collapsible as CollapsiblePrimitive } from "@base-ui/react/collapsible";
import { cn } from "cn";
import { ChevronDownIcon } from "lucide-react";

/** Something that a press on its trigger unfolds, and folds away again. */
export const Collapsible = CollapsiblePrimitive.Root;

export function CollapsibleTrigger({ className, ...props }: CollapsiblePrimitive.Trigger.Props) {
  return <CollapsiblePrimitive.Trigger className={cn("group text-left", className)} {...props} />;
}

/** Inside the trigger: points up while the panel is open. */
export function CollapsibleChevron({ className }: { className?: string }) {
  return (
    <ChevronDownIcon
      aria-hidden
      className={cn(
        "size-4 transition-transform duration-200 group-data-panel-open:rotate-180",
        className,
      )}
    />
  );
}

export function CollapsiblePanel({ className, ...props }: CollapsiblePrimitive.Panel.Props) {
  return (
    <CollapsiblePrimitive.Panel
      className={cn(
        // The margin leaves room for the ring around what has the focus.
        "h-(--collapsible-panel-height) overflow-clip transition-[height,opacity] duration-200 ease-out [overflow-clip-margin:0.25rem] data-ending-style:h-0 data-ending-style:opacity-0 data-starting-style:h-0 data-starting-style:opacity-0",
        className,
      )}
      {...props}
    />
  );
}
