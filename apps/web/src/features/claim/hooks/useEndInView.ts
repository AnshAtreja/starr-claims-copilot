import { type RefObject, useEffect } from "react";

/** Keeps the end of an element in the window while it grows: the page moves up by what is missing.
 * On a phone, what opens at the foot of a claim can need more room than the papers leave free, and
 * its buttons must not be below the edge. */
export function useEndInView(ref: RefObject<HTMLElement | null>) {
  useEffect(() => {
    const element = ref.current;
    if (!element) return;
    const sizes = new ResizeObserver(() => {
      const missing = element.getBoundingClientRect().bottom - window.innerHeight;
      if (missing >= 1) window.scrollBy(0, missing);
    });
    sizes.observe(element);
    return () => sizes.disconnect();
  }, [ref]);
}
