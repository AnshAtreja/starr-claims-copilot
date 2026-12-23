import type { ReactNode } from "react";
import { useSpotlight } from "../hooks/spotlight";
import type { Source, Spot } from "../types";

interface Props {
  id: string; // unique on the page
  label: string; // what the value is
  source: Source | null;
  children: ReactNode;
}

/** A value that was read from a page. Choosing it turns to that page and marks the place. */
export function SourceLink({ id, label, source, children }: Props) {
  const { spot, show, glanceAt } = useSpotlight();
  if (!source) return <span id={id}>{children}</span>;
  const here: Spot = { key: id, label, source };
  return (
    <button
      type="button"
      id={id}
      aria-pressed={spot?.key === id}
      title="Show where this was read"
      onClick={() => show(here)}
      onPointerEnter={() => glanceAt(here)}
      onPointerLeave={() => glanceAt(null)}
      className="-mx-1 rounded-sm px-1 text-left underline decoration-input decoration-dotted underline-offset-4 hover:bg-mark-faint aria-pressed:bg-mark aria-pressed:text-ink aria-pressed:no-underline"
    >
      {children}
    </button>
  );
}
