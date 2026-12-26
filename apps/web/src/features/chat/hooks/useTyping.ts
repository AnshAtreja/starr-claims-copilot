import { useEffect, useState } from "react";

const WORD_MS = 35;

/** How many of the words are on the screen. While somebody watches an answer come (`isLive`), it is
 * written out word by word, as it would be if the sentences did not come whole. */
export function useTyping(words: number, isLive: boolean): number {
  const [isWritten] = useState(
    () => isLive && !window.matchMedia("(prefers-reduced-motion: reduce)").matches,
  );
  const [shown, setShown] = useState(0);
  if (shown > words) setShown(words); // another model has started again
  const isBehind = isWritten && shown < words;
  useEffect(() => {
    if (!isBehind) return;
    const next = setTimeout(() => setShown((before) => before + 1), WORD_MS);
    return () => clearTimeout(next);
  }, [isBehind, shown]);
  return isWritten ? shown : words;
}
