import { ArrowLeftIcon } from "lucide-react";
import { Link } from "react-router";
import { buttonVariants } from "@/components/ui/button";
import { useQueueLeft } from "../hooks/useQueueLeft";

/** Back to the list, as it was when the officer left it. */
export function BackToQueue({ className }: { className?: string }) {
  const { to } = useQueueLeft();
  return (
    <Link
      to={to}
      aria-label="Back to the queue"
      className={buttonVariants({ variant: "ghost", className })}
    >
      <ArrowLeftIcon aria-hidden /> <span className="max-sm:hidden">Queue</span>
    </Link>
  );
}
