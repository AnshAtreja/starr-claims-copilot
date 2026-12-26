import { CircleUserRoundIcon, LogOutIcon } from "lucide-react";
import { Menu, MenuContent, MenuItem, MenuTrigger } from "@/components/ui/menu";
import { IconButton } from "@/components/IconButton";
import { type Me, useSignOut } from "../api/session";

const ROLES: Record<Me["role"], string> = {
  officer: "Claims officer",
  supervisor: "Supervisor",
};

/** Who is signed in, and the way out. */
export function ProfileMenu({ me }: { me: Me }) {
  const signOut = useSignOut();
  return (
    <Menu>
      <MenuTrigger
        render={
          <IconButton label="Your account" size="icon" disabled={signOut.isPending}>
            <CircleUserRoundIcon className="size-5 text-blue" />
          </IconButton>
        }
      />
      <MenuContent>
        <div className="mb-1.5 border-b px-2.5 pt-1.5 pb-2.5">
          <p className="font-semibold">{me.name}</p>
          <p className="text-sm text-muted-foreground">{ROLES[me.role]}</p>
        </div>
        <MenuItem onClick={() => signOut.mutate()}>
          <LogOutIcon aria-hidden /> Sign out
        </MenuItem>
      </MenuContent>
    </Menu>
  );
}
