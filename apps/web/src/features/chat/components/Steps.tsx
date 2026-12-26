import {
  BookOpenTextIcon,
  CalculatorIcon,
  CircleAlertIcon,
  FileSearchIcon,
  FolderOpenIcon,
  type LucideIcon,
  RefreshCwIcon,
  SparklesIcon,
} from "lucide-react";
import { useState } from "react";
import { IconText } from "@/components/IconText";
import {
  Collapsible,
  CollapsibleChevron,
  CollapsiblePanel,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import { Spinner } from "@/components/ui/spinner";
import type { Page } from "@/features/claim/types";
import type { Step } from "../types";
import { whatWasDone } from "../words";

interface Props {
  steps: Step[];
  papers: Page[];
  now: string | null; // what it is doing; null: it has finished
}

function look({ kind, page_id, clause_id }: Step): { icon: LucideIcon; colour: string } {
  switch (kind) {
    case "opened":
      return { icon: FolderOpenIcon, colour: "text-blue" };
    case "asked":
      return { icon: SparklesIcon, colour: "text-violet" };
    case "next_model":
      return { icon: RefreshCwIcon, colour: "text-amber" };
    case "left_out":
      return { icon: CircleAlertIcon, colour: "text-amber" };
    case "found":
      if (page_id) return { icon: FileSearchIcon, colour: "text-green" };
      return { icon: clause_id ? BookOpenTextIcon : CalculatorIcon, colour: "text-teal" };
  }
}

/** What the copilot does for an answer: open while it is at work, and folded away afterwards. */
export function Steps({ steps, papers, now }: Props) {
  const [chosen, setChosen] = useState<boolean | null>(null); // null: nobody has pressed it
  return (
    <Collapsible open={chosen ?? now !== null} onOpenChange={setChosen}>
      <CollapsibleTrigger className="flex w-fit items-center gap-1.5 rounded-md text-muted-foreground hover:text-foreground">
        {now && <Spinner />}
        {now ?? "What the copilot did"}
        <CollapsibleChevron />
      </CollapsibleTrigger>
      <CollapsiblePanel>
        <ol className="grid gap-1.5 pt-2 text-muted-foreground">
          {steps.map((step, n) => (
            <li key={n} className="appear">
              <IconText {...look(step)}>{whatWasDone(step, papers)}</IconText>
            </li>
          ))}
        </ol>
      </CollapsiblePanel>
    </Collapsible>
  );
}
