import { Link } from "react-router";

export function NotFound() {
  return (
    <div className="grid gap-2 p-8">
      <title>No such page, Starr Health claims</title>
      <h1 className="text-title font-semibold">There is no such page</h1>
      <p>
        <Link to="/" className="underline underline-offset-4">
          Go to the queue
        </Link>
      </p>
    </div>
  );
}

/** A mistake in the app itself. Nothing was decided or lost: decisions are saved by the server. */
export function Broken() {
  return (
    <main className="grid gap-2 p-8">
      <h1 className="text-title font-semibold">This page has stopped working</h1>
      <p>
        <a href={window.location.href} className="underline underline-offset-4">
          Load it again
        </a>
      </p>
    </main>
  );
}
