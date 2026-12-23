import { useState } from "react";
import { rupees, sentence } from "@/lib/format";
import { useSpotlight } from "../hooks/spotlight";
import type { Line } from "../types";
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
    <tbody className="border-t border-rule">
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
            className={`-mx-1 rounded-paper px-1 text-left font-medium underline decoration-edge decoration-dotted underline-offset-4 ${spot?.key === id ? "bg-mark" : ""}`}
          >
            {line.description}
          </button>
          {!inWorking && (
            <p className="text-small text-soft">
              {reasons.join(". ") ||
                (line.category ? "Paid as billed" : "Not in any policy category yet")}
            </p>
          )}
        </th>
        <td className="money py-2 pl-4 text-right">
          {line.billed === null ? "Unreadable" : rupees(line.billed)}
        </td>
        <td className="money py-2 pl-4 text-right font-semibold">{rupees(line.payable)}</td>
      </tr>
      {isOpen && (
        <tr>
          <td colSpan={3} className="pb-4">
            <Working line={line} clauses={clauses} />
          </td>
        </tr>
      )}
    </tbody>
  );
}
