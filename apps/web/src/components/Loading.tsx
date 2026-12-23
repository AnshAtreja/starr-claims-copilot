import { Spinner } from "@/components/ui/spinner";

/** Names what is on its way, so that a slow answer is not a blank page. */
export function Loading({ what }: { what: string }) {
  return (
    <p role="status" className="flex items-center gap-2 p-6 text-muted-foreground">
      <Spinner /> Loading {what}
    </p>
  );
}
