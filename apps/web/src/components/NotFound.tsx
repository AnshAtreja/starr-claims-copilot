import { FileQuestionMarkIcon } from "lucide-react";
import { Link } from "react-router";
import { Blank } from "@/components/Blank";
import { buttonVariants } from "@/components/ui/button";

/** Where an address leads nowhere. */
export function NotFound({ what }: { what: "page" | "claim" }) {
  return (
    <Blank icon={FileQuestionMarkIcon} colour="text-blue" title={<h1>There is no such {what}</h1>}>
      <title>{`No such ${what}, Starr Health claims`}</title>
      <Link to="/" className={buttonVariants({ variant: "outline" })}>
        Go to the queue
      </Link>
    </Blank>
  );
}
