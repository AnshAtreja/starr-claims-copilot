import { ChartColumnIcon, FilePlusIcon, InboxIcon } from "lucide-react";
import { NavLink } from "react-router";
import { Brand } from "@/components/Brand";
import { ThemeSwitch } from "@/components/ThemeSwitch";
import type { Me } from "@/features/session/api/session";
import { ProfileMenu } from "@/features/session/components/ProfileMenu";

const PLACES = [
  { to: "/", name: "Queue", Icon: InboxIcon, colour: "text-blue" },
  { to: "/claims/new", name: "New claim", Icon: FilePlusIcon, colour: "text-green" },
  { to: "/metrics", name: "Metrics", Icon: ChartColumnIcon, colour: "text-violet" },
];

export function TopBar({ me }: { me: Me }) {
  return (
    <header className="z-20 flex min-h-(--top-bar) flex-wrap items-center gap-x-3 gap-y-1 border-b bg-card px-4 py-2 sm:gap-x-6 sm:px-6 lg:sticky lg:top-(--away)">
      <a
        href="#content"
        className="absolute -top-20 left-4 z-20 rounded-md border bg-card px-3 py-2 focus:top-2"
      >
        Skip to the page
      </a>
      <Brand />
      <nav aria-label="Main" className="flex gap-1 max-md:order-last max-md:w-full">
        {PLACES.map(({ to, name, Icon, colour }) => (
          <NavLink
            key={to}
            to={to}
            end
            className="flex items-center gap-2 rounded-md px-2 py-1.5 text-sm font-medium whitespace-nowrap text-muted-foreground hover:bg-muted hover:text-foreground aria-[current=page]:bg-accent aria-[current=page]:text-foreground sm:px-3"
          >
            <Icon aria-hidden className={`size-4 ${colour}`} /> {name}
          </NavLink>
        ))}
      </nav>
      <div className="ml-auto flex items-center gap-1">
        <ThemeSwitch />
        <ProfileMenu me={me} />
      </div>
    </header>
  );
}
