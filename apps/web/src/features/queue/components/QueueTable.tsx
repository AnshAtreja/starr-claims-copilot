import { cn } from "cn";
import type { KeyboardEvent } from "react";
import { Link, useLocation } from "react-router";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { QueueItem, View } from "../api/queue";
import type { FromQueue } from "../hooks/useQueueLeft";
import { COLUMNS, LINES } from "./columns";

const CAPTIONS: Record<View, string> = {
  open: "Claims waiting for a decision, the longest wait first",
  processing: "Claims being read",
  decided: "Decided claims, the latest first",
  deleted: "Deleted claims, the last received first",
};

/** A claim is a row, or a few lines where the window is too narrow for all the columns. */
export function QueueTable({ view, items }: { view: View; items: QueueItem[] }) {
  const columns = COLUMNS[view];
  const from: FromQueue = { queue: useLocation().search };
  return (
    <Table className="max-columns:block">
      <caption className="sr-only">{CAPTIONS[view]}</caption>
      <TableHeader className="bg-muted max-columns:sr-only">
        <TableRow className="hover:bg-transparent">
          <TableHead className="pr-4 pl-6 text-muted-foreground">Claim</TableHead>
          {columns.map(({ head, money }) => (
            <TableHead
              key={head}
              className={`pr-4 text-muted-foreground ${money ? "text-right" : ""}`}
            >
              {head}
            </TableHead>
          ))}
        </TableRow>
      </TableHeader>
      <TableBody className="max-columns:block">
        {items.map((item) => (
          <TableRow
            key={item.id}
            className={cn(
              "relative max-columns:grid max-columns:grid-cols-[minmax(5.5rem,auto)_1fr_auto] max-columns:gap-x-3 max-columns:px-4 max-columns:py-3 md:max-columns:grid-cols-[9rem_12rem_1fr_auto]",
              LINES[view],
            )}
          >
            <TableHead
              scope="row"
              style={{ gridArea: "claim" }}
              className="h-12 pr-4 pl-6 font-semibold max-columns:h-auto max-columns:px-0 max-columns:py-0.5 max-columns:whitespace-normal max-columns:wrap-anywhere"
            >
              <Link
                to={`/claims/${item.id}`}
                state={from}
                data-claim
                onKeyDown={moveBetweenRows}
                className="after:absolute after:inset-0 focus-visible:outline-none focus-visible:after:outline-2 focus-visible:after:-outline-offset-2 focus-visible:after:outline-ring"
              >
                {item.external_id}
              </Link>
            </TableHead>
            {columns.map(({ head, area, cell, money, className }) => (
              <TableCell
                key={head}
                style={{ gridArea: area }}
                className={cn(
                  "pr-4 max-columns:px-0 max-columns:py-0.5 max-columns:whitespace-normal max-columns:empty:p-0",
                  money && "money text-right max-columns:font-semibold",
                  className,
                )}
              >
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
