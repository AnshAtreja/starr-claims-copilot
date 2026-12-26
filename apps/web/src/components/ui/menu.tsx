import { Menu as MenuPrimitive } from "@base-ui/react/menu";

/** A few things to do, behind a button. */
export const Menu = MenuPrimitive.Root;
export const MenuTrigger = MenuPrimitive.Trigger;

export function MenuContent({ children }: MenuPrimitive.Popup.Props) {
  return (
    <MenuPrimitive.Portal>
      <MenuPrimitive.Positioner align="end" sideOffset={6} collisionPadding={8} className="z-50">
        <MenuPrimitive.Popup className="min-w-52 origin-(--transform-origin) rounded-lg border bg-popover p-1.5 shadow-lg transition-[opacity,scale] duration-150 ease-out outline-none data-ending-style:scale-97 data-ending-style:opacity-0 data-starting-style:scale-97 data-starting-style:opacity-0">
          {children}
        </MenuPrimitive.Popup>
      </MenuPrimitive.Positioner>
    </MenuPrimitive.Portal>
  );
}

export function MenuItem(props: Omit<MenuPrimitive.Item.Props, "className">) {
  return (
    <MenuPrimitive.Item
      className="flex cursor-pointer items-center gap-2 rounded-md px-2.5 py-2 text-sm font-medium outline-none data-highlighted:bg-muted [&_svg]:size-4"
      {...props}
    />
  );
}
