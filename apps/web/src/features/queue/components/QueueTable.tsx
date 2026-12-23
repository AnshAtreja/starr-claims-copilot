import type { KeyboardEvent } from "react";
import { Link } from "react-router";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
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
    <Table>
      <caption className="sr-only">{CAPTIONS[view]}</caption>
      <TableHeader className="bg-muted">
        <TableRow className="hover:bg-transparent">
          <TableHead className="pr-4 pl-6 text-muted-foreground">Claim</TableHead>
          {columns.map(({ head, money }) => (
            <TableHead
              key={head}
              className={`pr-6 text-muted-foreground ${money ? "text-right" : ""}`}
            >
              {head}
            </TableHead>
          ))}
        </TableRow>
      </TableHeader>
      <TableBody>
        {items.map((item) => (
          <TableRow key={item.id} className="relative">
            <TableHead scope="row" className="h-12 pr-4 pl-6 font-semibold">
              <Link
                to={`/claims/${item.id}`}
                data-claim
                onKeyDown={moveBetweenRows}
                className="after:absolute after:inset-0 focus-visible:outline-none focus-visible:after:outline-2 focus-visible:after:-outline-offset-2 focus-visible:after:outline-ring"
              >
                {item.external_id}
              </Link>
            </TableHead>
            {columns.map(({ head, cell, money }) => (
              <TableCell key={head} className={`pr-6 ${money ? "money text-right" : ""}`}>
                {cell(item)}
              </TableCell>
            ))}
          </TableRow>
        ))}
      </TableBody>
    </Table>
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
