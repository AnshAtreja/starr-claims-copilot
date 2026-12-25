const page = document.documentElement;

/** From the light look to the dark one, and back. Until an officer switches, the page looks as their
 * computer is set, and it does so again once they are back at that. The colours in index.css follow
 * from `data-theme`; public/theme.js puts it on the page again at the next visit. */
export function switchTheme() {
  const system = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  const next = (page.dataset.theme ?? system) === "dark" ? "light" : "dark";
  if (next === system) {
    localStorage.removeItem("theme");
    delete page.dataset.theme;
  } else {
    localStorage.setItem("theme", next);
    page.dataset.theme = next;
  }
}
