import { MoonIcon, SunIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import { switchTheme } from "@/lib/theme";

/** Shows the look it leads to. The page knows which one is on, so this has nothing to remember. */
export function ThemeSwitch() {
  return (
    <Button variant="ghost" onClick={switchTheme}>
      <MoonIcon aria-hidden className="text-violet dark:hidden" />
      <SunIcon aria-hidden className="hidden text-amber dark:block" />
      <span className="max-lg:sr-only">
        <span className="dark:hidden">Dark mode</span>
        <span className="hidden dark:inline">Light mode</span>
      </span>
    </Button>
  );
}
