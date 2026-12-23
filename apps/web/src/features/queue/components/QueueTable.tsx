import type { KeyboardEvent } from "react";
import { Link } from "react-router";
import type { QueueItem, View } from "../api/queue";
import { COLUMNS } from "./columns";

const CAPTIONS: Record<View, string> = {
  open: "Claims waiting for a decision, the longest wait first",
  processing: "Claims being read",
  decided: "Decided claims, the latest first",
};

export function QueueTable({ view, items }: { view: View; items: QueueItem[] }) {
  const columns = COLUMNS[view];
  return (
    <div className="overflow-x-auto">
      <table className="w-full border-collapse text-left whitespace-nowrap">
        <caption className="sr-only">{CAPTIONS[view]}</caption>
        <thead className="text-small text-soft">
          <tr className="border-b border-rule">
            <th className="py-2 pr-6 pl-6 font-medium">Claim</th>
            {columns.map(({ head, money }) => (
              <th key={head} className={`py-2 pr-6 font-medium ${money ? "text-right" : ""}`}>
                {head}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <tr key={item.id} className="relative border-b border-rule hover:bg-shade">
              <th scope="row" className="py-2.5 pr-6 pl-6 font-semibold">
                <Link
                  to={`/claims/${item.id}`}
                  data-claim
                  onKeyDown={moveBetweenRows}
                  className="after:absolute after:inset-0 focus-visible:outline-none focus-visible:after:outline-2 focus-visible:after:-outline-offset-2 focus-visible:after:outline-ink"
                >
                  {item.external_id}
                </Link>
              </th>
              {columns.map(({ head, cell, money }) => (
                <td key={head} className={`py-2.5 pr-6 ${money ? "money text-right" : ""}`}>
                  {cell(item)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** The arrow keys go from claim to claim; Enter opens one, as on any link. */
function moveBetweenRows(event: KeyboardEvent<HTMLAnchorElement>) {
  const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
  if (!step) return;
  event.preventDefault();
  const table = event.currentTarget.closest("table");
  const links = [...(table?.querySelectorAll<HTMLElement>("a[data-claim]") ?? [])];
  links[links.indexOf(event.currentTarget) + step]?.focus();
}
