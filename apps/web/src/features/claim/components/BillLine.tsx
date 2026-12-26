import { cn } from "cn";
import { ChevronDownIcon } from "lucide-react";
import { useState } from "react";
import { InHindi } from "@/components/InHindi";
import { Unfold } from "@/components/Unfold";
import { rupees, sentence } from "@/lib/format";
import { useSpotlight } from "../hooks/spotlight";
import type { Line } from "../types";
import { CompareWithPage } from "./CompareWithPage";
import { Working } from "./Working";

interface Props {
  line: Line;
  clauses: Readonly<Record<string, string>>;
}

/** One line of the bill. Choosing it marks it on the paper and opens how its amount came about. */
export function BillLine({ line, clauses }: Props) {
  const { spot, show, glanceAt } = useSpotlight();
  const [isOpen, setOpen] = useState(false);
  const id = `line-${line.position}`;
  const here = line.source && { key: id, label: line.description, source: line.source };
  const reasons = line.steps.filter((step) => step.clause_id).map((step) => sentence(step.note));
  const inWorking = isOpen && reasons.length > 0;

  function toggle() {
    setOpen(!isOpen);
    if (!isOpen && here) show(here);
  }

  return (
    <tbody className="border-t">
      <tr
        className="align-top hover:bg-mark-faint"
        onPointerEnter={() => glanceAt(here)}
        onPointerLeave={() => glanceAt(null)}
      >
        <th scope="row" className="py-2 font-normal">
          <button
            type="button"
            id={id}
            aria-expanded={isOpen}
            onClick={toggle}
            className={cn(
              "-mx-1 flex min-h-6 items-center gap-1 rounded-sm px-1 text-left font-medium",
              spot?.key === id && "bg-mark text-ink",
            )}
          >
            {line.description}
            <ChevronDownIcon
              aria-hidden
              className={cn(
                "size-4 opacity-60 transition-transform duration-200",
                isOpen && "rotate-180",
              )}
            />
          </button>
          {line.written && <InHindi>{line.written}</InHindi>}
          {line.needs_a_look && <CompareWithPage />}
          <Unfold isOpen={!inWorking}>
            <p className="text-muted-foreground">
              {reasons.join(". ") ||
                (line.category ? "Paid as billed" : "Not in any policy category yet")}
            </p>
          </Unfold>
        </th>
        <td className="money py-2 pl-4 text-right">
          {line.billed === null ? "Unreadable" : rupees(line.billed)}
        </td>
        <td className="money py-2 pl-4 text-right font-semibold">{rupees(line.payable)}</td>
      </tr>
      <tr aria-hidden={!isOpen}>
        <td colSpan={3}>
          <Unfold isOpen={isOpen}>
            <div className="pb-4">
              <Working line={line} clauses={clauses} />
            </div>
          </Unfold>
        </td>
      </tr>
    </tbody>
  );
}
