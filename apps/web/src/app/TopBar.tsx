import { NavLink } from "react-router";
import { Button } from "@/components/ui/Button";
import { type Me, useSignOut } from "@/features/session/api/session";

const PLACES = [
  { to: "/", name: "Queue" },
  { to: "/claims/new", name: "New claim" },
  { to: "/metrics", name: "Metrics" },
];

export function TopBar({ me }: { me: Me }) {
  const signOut = useSignOut();
  return (
    <header className="z-20 flex min-h-(--top-bar) flex-wrap items-center gap-x-8 gap-y-1 bg-desk px-4 py-2 sm:px-6 lg:sticky lg:top-0">
      <a
        href="#content"
        className="absolute -top-20 left-4 z-20 rounded-control bg-sheet px-3 py-2 focus:top-2"
      >
        Skip to the page
      </a>
      <p className="text-lead font-semibold font-stretch-semi-expanded">Starr Health claims</p>
      <nav aria-label="Main" className="order-last flex w-full gap-5 sm:order-none sm:w-auto">
        {PLACES.map(({ to, name }) => (
          <NavLink
            key={to}
            to={to}
            end
            className="border-b-2 border-transparent py-1 hover:border-edge aria-[current=page]:border-ink aria-[current=page]:font-semibold"
          >
            {name}
          </NavLink>
        ))}
      </nav>
      <div className="ml-auto flex items-center gap-4">
        <p className="font-medium text-sign">{me.name}</p>
        <Button look="quiet" busy={signOut.isPending} onClick={() => signOut.mutate()}>
          Sign out
        </Button>
      </div>
    </header>
  );
}
