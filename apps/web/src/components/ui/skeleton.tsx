import { cn } from "cn";

/** Holds the place of something that is still on its way. */
export function Skeleton({ className }: { className?: string }) {
  return <div className={cn("h-4 animate-pulse rounded-md bg-border", className)} />;
}
