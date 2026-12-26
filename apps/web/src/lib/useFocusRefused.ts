import { useEffect } from "react";
import type { ApiError } from "./api";

/** After a refusal, the first control that is wrong gets the focus: a screen reader then says what
 * is wrong with it, and it is on the screen. */
export function useFocusRefused(error: ApiError | null) {
  useEffect(() => {
    if (error) document.querySelector<HTMLElement>("main [aria-invalid=true]")?.focus();
  }, [error]);
}
