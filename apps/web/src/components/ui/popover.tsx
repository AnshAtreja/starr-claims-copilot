import { Popover as PopoverPrimitive } from "@base-ui/react/popover";
import type { ReactElement, ReactNode } from "react";

const WAIT_MS = 200; // so that a pointer on its way elsewhere brings nothing up

interface Props {
  title: string;
  children: ReactNode;
  trigger: ReactElement; // a button
}

/** A few words behind a button, which also come up while the pointer is on it. Unlike a tooltip it
 * opens with a finger, and a screen reader reads it out. */
export function Popover({ title, children, trigger }: Props) {
  return (
    <PopoverPrimitive.Root>
      <PopoverPrimitive.Trigger openOnHover delay={WAIT_MS} render={trigger} />
      <PopoverPrimitive.Portal>
        <PopoverPrimitive.Positioner
          side="top"
          sideOffset={6}
          collisionPadding={12}
          className="z-50"
        >
          <PopoverPrimitive.Popup className="grid max-w-72 origin-(--transform-origin) gap-1 rounded-lg border bg-popover p-3 text-sm shadow-lg transition-[opacity,scale] duration-150 ease-out outline-none data-ending-style:scale-97 data-ending-style:opacity-0 data-starting-style:scale-97 data-starting-style:opacity-0">
            <PopoverPrimitive.Title className="font-semibold">{title}</PopoverPrimitive.Title>
            <PopoverPrimitive.Description render={<div />} className="grid gap-1.5">
              {children}
            </PopoverPrimitive.Description>
          </PopoverPrimitive.Popup>
        </PopoverPrimitive.Positioner>
      </PopoverPrimitive.Portal>
    </PopoverPrimitive.Root>
  );
}
