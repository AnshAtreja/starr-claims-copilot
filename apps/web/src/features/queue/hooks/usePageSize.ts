import { useState } from "react";

export const PAGE_SIZES = [10, 25, 50, 100] as const;
const USUAL = 10;
const KEPT_AS = "claims-per-page";

/** How many claims the queue shows at a time. It is the officer's habit, not a part of what they are
 * looking for, so this browser remembers it and the address does not say it. */
export function usePageSize() {
  const [pageSize, setPageSize] = useState(readPageSize);
  function choose(next: number) {
    localStorage.setItem(KEPT_AS, String(next));
    setPageSize(next);
  }
  return [pageSize, choose] as const;
}

function readPageSize(): number {
  const kept = Number(localStorage.getItem(KEPT_AS));
  return PAGE_SIZES.find((size) => size === kept) ?? USUAL;
}
