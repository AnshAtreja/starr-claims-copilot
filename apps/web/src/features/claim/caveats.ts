import { sentence } from "@/lib/format";
import { nameOf } from "./pages";
import type { DraftedClaim, Page } from "./types";

const names = new Intl.ListFormat("en-GB");

/** What the copilot could not verify or had to choose, unless the draft's reasons say it already. */
export function caveatsOf({ draft, adjudication, pages }: DraftedClaim): string[] {
  const isSaid = (text: string) => draft.reasons.some((reason) => reason.startsWith(text));
  const findings = adjudication?.findings.map(({ text }) => text) ?? [];
  const about = [
    ...findings.filter((text) => !isSaid(text)),
    ...(adjudication?.member.notes ?? []),
    ...new Set(pages.flatMap((page) => page.notes)),
  ];
  return [...new Set(about)].map((note) => {
    const noted = pages.filter((page) => page.notes.includes(note));
    return sentence(noted.length ? `${called(noted, pages)}: ${note}` : note);
  });
}

function called(some: Page[], pages: Page[]): string {
  if (some.length > 3 && some.length === pages.length) return `All ${some.length} pages`;
  return names.format(some.map((page) => nameOf(page, pages)));
}
