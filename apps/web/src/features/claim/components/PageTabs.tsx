import { pageName } from "@/lib/words";
import type { Page } from "../types";

interface Props {
  pages: Page[];
  current: string;
  onTurn: (pageId: string) => void;
}

/** The dividers of the claim's file. Pages of one kind are numbered. */
export function PageTabs({ pages, current, onTurn }: Props) {
  return (
    <div
      role="group"
      aria-label="Pages"
      className="flex shrink-0 gap-0.5 overflow-x-auto px-3 pt-1"
    >
      {pages.map((page) => (
        <button
          key={page.id}
          type="button"
          aria-pressed={page.id === current}
          onClick={() => onTurn(page.id)}
          className="rounded-t-control px-4 py-2 font-medium whitespace-nowrap text-soft hover:text-ink aria-pressed:bg-baize aria-pressed:text-ink"
        >
          {tabName(page, pages)}
        </button>
      ))}
    </div>
  );
}

function tabName(page: Page, pages: Page[]): string {
  const alike = pages.filter((other) => other.doc_type === page.doc_type);
  const name = pageName(page.doc_type);
  return alike.length > 1 ? `${name} ${alike.indexOf(page) + 1}` : name;
}
