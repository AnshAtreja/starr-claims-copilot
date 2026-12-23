import { CircleAlertIcon } from "lucide-react";
import { Blank } from "@/components/Blank";
import { buttonVariants } from "@/components/ui/button";

/** A mistake in the app itself. Nothing was decided or lost: decisions are saved by the server. */
export function Broken() {
  return (
    <main>
      <Blank
        icon={CircleAlertIcon}
        colour="text-red"
        title={<h1>This page has stopped working</h1>}
      >
        <a href={window.location.href} className={buttonVariants({ variant: "outline" })}>
          Load it again
        </a>
      </Blank>
    </main>
  );
}
