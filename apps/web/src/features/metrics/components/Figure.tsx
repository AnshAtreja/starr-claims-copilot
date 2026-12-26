import type { ReactNode } from "react";

/** The number a card is about, and what it counts. */
export function Figure({ value, children }: { value: string; children: ReactNode }) {
  return (
    <p className="grid gap-1.5">
      <span className="block text-5xl font-semibold">{value}</span>
      <span>{children}</span>
    </p>
  );
}
