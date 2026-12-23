import { Outlet } from "react-router";
import { Button } from "@/components/ui/button";
import { Loading } from "@/components/Loading";
import { Notice } from "@/components/Notice";
import { useSession } from "@/features/session/api/session";
import { SignInPage } from "@/features/session/components/SignInPage";
import { TopBar } from "./TopBar";

/** Every page is inside it: without a session, the sign-in form takes the page's place, and the
 * page is there once somebody has signed in. */
export function AppShell() {
  const session = useSession();
  if (session.isPending) return <Loading what="the workbench" />;
  if (session.isError) {
    return (
      <main className="mx-auto grid max-w-xl gap-4 p-8">
        <Notice tone="problem">{session.error.message}</Notice>
        <Button
          variant="outline"
          className="justify-self-start"
          onClick={() => void session.refetch()}
        >
          Try again
        </Button>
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
    </>
  );
}
