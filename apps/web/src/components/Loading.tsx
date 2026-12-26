import { cn } from "cn";
import type { ReactNode } from "react";

interface Props {
  what: string;
  children: ReactNode; // skeletons, in the shape of what is on its way
  className?: string;
}

/** Shows the shape of what is on its way, and tells screen readers its name. A quick answer comes
 * before the shape does, and nothing flickers. */
export function Loading({ what, children, className }: Props) {
  return (
    <div
      role="status"
      className={cn("transition-opacity delay-150 duration-150 starting:opacity-0", className)}
    >
      <span className="sr-only">Loading {what}</span>
      <div aria-hidden>{children}</div>
    </div>
  );
}
