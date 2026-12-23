import type { ReactNode } from "react";
import { DECISIONS, type Decision } from "@/lib/words";

const COLOURS: Record<Decision, string> = {
  approve: "text-sign",
  partial: "text-sign",
  reject: "text-pencil",
  query: "text-query",
};

/** A full disc pays in full, half a disc pays a part. Told apart by shape and word, not colour. */
const SHAPES: Record<Decision, ReactNode> = {
  approve: <circle cx="8" cy="8" r="7" fill="currentColor" />,
  partial: (
    <>
      <circle cx="8" cy="8" r="6" fill="none" stroke="currentColor" strokeWidth="2" />
      <path d="M8 2a6 6 0 0 0 0 12z" fill="currentColor" />
    </>
  ),
  reject: <path d="m3 3 10 10M13 3 3 13" stroke="currentColor" strokeWidth="2.5" />,
  query: (
    <path
      d="M4.5 5.5a3.5 3.5 0 1 1 5 3.2c-1 .5-1.5 1-1.5 2.3M8 13v2"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
    />
  ),
};

export function DecisionMark({ decision }: { decision: Decision }) {
  return (
    <span className="inline-flex items-baseline gap-2 font-medium whitespace-nowrap">
      <svg
        viewBox="0 0 16 16"
        className={`size-4 shrink-0 self-center ${COLOURS[decision]}`}
        aria-hidden
      >
        {SHAPES[decision]}
      </svg>
      {DECISIONS[decision]}
    </span>
  );
}
