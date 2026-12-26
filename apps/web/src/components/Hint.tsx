import { CircleQuestionMarkIcon } from "lucide-react";
import type { ReactNode } from "react";
import { Popover } from "@/components/ui/popover";

interface Props {
  about: string; // as it is called on the page
  children: ReactNode;
}

/** The small "?" beside something whose name does not say enough: what it is, or what it does. */
export function Hint({ about, children }: Props) {
  return (
    <Popover
      title={about}
      trigger={
        <button
          type="button"
          aria-label={`What is this: ${about}`}
          className="-m-1 inline-grid size-6 shrink-0 place-items-center rounded-full text-muted-foreground hover:text-foreground data-popup-open:text-foreground"
        >
          <CircleQuestionMarkIcon aria-hidden className="size-4" />
        </button>
      }
    >
      {children}
    </Popover>
  );
}
