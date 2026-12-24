import { pageName } from "@/lib/words";
import type { Page } from "./types";

/** What a page is called on this claim. Pages of one kind are numbered. */
export function nameOf(page: Page, pages: Page[]): string {
  const alike = pages.filter((other) => other.doc_type === page.doc_type);
  const name = pageName(page.doc_type);
  return alike.length > 1 ? `${name} ${alike.indexOf(page) + 1}` : name;
}
