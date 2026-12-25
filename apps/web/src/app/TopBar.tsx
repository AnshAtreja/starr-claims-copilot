import { ChartColumnIcon, FilePlusIcon, InboxIcon, LogOutIcon } from "lucide-react";
import { NavLink } from "react-router";
import { Button } from "@/components/ui/button";
import { ThemeSwitch } from "@/components/ThemeSwitch";
import { type Me, useSignOut } from "@/features/session/api/session";

const PLACES = [
  { to: "/", name: "Queue", Icon: InboxIcon, colour: "text-blue" },
  { to: "/claims/new", name: "New claim", Icon: FilePlusIcon, colour: "text-green" },
  { to: "/metrics", name: "Metrics", Icon: ChartColumnIcon, colour: "text-violet" },
];

export function TopBar({ me }: { me: Me }) {
  const signOut = useSignOut();
  return (
    <header className="z-20 flex min-h-(--top-bar) flex-wrap items-center gap-x-3 gap-y-1 border-b bg-card px-4 py-2 sm:gap-x-6 sm:px-6 lg:sticky lg:top-0">
      <a
        href="#content"
        className="absolute -top-20 left-4 z-20 rounded-md border bg-card px-3 py-2 focus:top-2"
      >
        Skip to the page
      </a>
      <p className="flex items-center gap-2 text-lg font-semibold">
        <img src="/icon.svg" alt="" className="size-7" /> Starr Health claims
      </p>
      <nav aria-label="Main" className="order-last flex w-full gap-1 sm:order-none sm:w-auto">
        {PLACES.map(({ to, name, Icon, colour }) => (
          <NavLink
            key={to}
            to={to}
            end
            className="flex items-center gap-2 rounded-md px-3 py-1.5 text-sm font-medium text-muted-foreground hover:bg-muted hover:text-foreground aria-[current=page]:bg-accent aria-[current=page]:text-foreground"
          >
            <Icon aria-hidden className={`size-4 ${colour}`} /> {name}
          </NavLink>
        ))}
      </nav>
      <div className="ml-auto flex items-center gap-1">
        <p className="mr-2 text-sm font-medium max-sm:hidden">{me.name}</p>
        <ThemeSwitch />
        <Button variant="ghost" busy={signOut.isPending} onClick={() => signOut.mutate()}>
          <LogOutIcon aria-hidden /> <span className="max-sm:sr-only">Sign out</span>
        </Button>
      </div>
    </header>
  );
}
