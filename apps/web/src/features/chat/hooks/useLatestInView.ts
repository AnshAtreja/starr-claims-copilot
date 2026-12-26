import { type RefObject, useEffect } from "react";

const ABOVE = 16; // the space above it, in pixels
const BY_HAND = ["wheel", "touchmove", "pointerdown", "keydown"];

/** Keeps the last thing in a list at the top of it while it grows, so that it has all the room there
 * is. Whoever scrolls or presses something there is left where they are, until the next one comes. */
export function useLatestInView(list: RefObject<HTMLElement | null>, latest: string | undefined) {
  useEffect(() => {
    const [box, last] = [list.current, list.current?.lastElementChild];
    if (!box || !(last instanceof HTMLElement)) return;
    const show = () => box.scrollTo({ top: last.offsetTop - ABOVE });
    show();
    const growing = new ResizeObserver(show);
    growing.observe(last);
    const leave = () => growing.disconnect();
    for (const event of BY_HAND) box.addEventListener(event, leave, { passive: true });
    return () => {
      leave();
      for (const event of BY_HAND) box.removeEventListener(event, leave);
    };
  }, [list, latest]);
}
