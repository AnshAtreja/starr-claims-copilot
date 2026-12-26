import { type Location, Outlet, ScrollRestoration } from "react-router";
import { CouldNotLoad } from "@/components/CouldNotLoad";
import { Loading } from "@/components/Loading";
import { Skeleton } from "@/components/ui/skeleton";
import { useSession } from "@/features/session/api/session";
import { SignInPage } from "@/features/session/components/SignInPage";
import { ServerAway } from "./ServerAway";
import { TopBar } from "./TopBar";

/** The queue keeps its place, whichever way somebody comes back to it. Other pages start at the top,
 * unless the browser's own back button leads to them. */
const placeOf = ({ key, pathname, search }: Location) => (pathname === "/" ? `/${search}` : key);

export function AppShell() {
  return (
    <>
      <ServerAway />
      <Workbench />
    </>
  );
}

/** Every page is inside it: without a session, the sign-in form takes the page's place, and the
 * page is there once somebody has signed in. */
function Workbench() {
  const session = useSession();
  if (session.isPending) {
    return (
      <Loading what="the workbench">
        <div className="flex h-(--top-bar) items-center border-b bg-card px-4 sm:px-6">
          <Skeleton className="h-6 w-44" />
        </div>
      </Loading>
    );
  }
  if (session.isError) {
    return (
      <main className="mx-auto max-w-xl p-8">
        <CouldNotLoad
          what="The workbench"
          why={session.error.message}
          isTrying={session.isFetching}
          onRetry={session.refetch}
        />
      </main>
    );
  }
  if (!session.data) return <SignInPage />;
  return (
    <>
      <TopBar me={session.data} />
      <main id="content" tabIndex={-1} className="outline-none">
        <Outlet />
      </main>
      <ScrollRestoration getKey={placeOf} />
    </>
  );
}
