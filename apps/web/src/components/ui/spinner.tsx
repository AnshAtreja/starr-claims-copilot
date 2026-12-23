import { cn } from "cn";
import { Loader2Icon } from "lucide-react";

/** The words beside it say what is going on. */
export function Spinner({ className }: { className?: string }) {
  return <Loader2Icon aria-hidden className={cn("size-4 animate-spin", className)} />;
}
