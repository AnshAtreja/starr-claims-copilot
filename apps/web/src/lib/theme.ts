import { useState } from "react";

export type Theme = "light" | "dark" | "system";

const page = document.documentElement;

/** The look the officer chose. "system" is no choice: the page is then as the computer is set.
 * The colours in index.css follow from `data-theme`; public/theme.js puts it back on the next visit. */
export function useTheme() {
  const [theme, setTheme] = useState((page.dataset.theme ?? "system") as Theme);

  function choose(next: Theme) {
    if (next === "system") {
      localStorage.removeItem("theme");
      delete page.dataset.theme;
    } else {
      localStorage.setItem("theme", next);
      page.dataset.theme = next;
    }
    setTheme(next);
  }

  return { theme, choose };
}
