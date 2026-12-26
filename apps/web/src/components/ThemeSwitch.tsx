import { MoonIcon, SunIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Tooltip } from "@/components/ui/tooltip";
import { switchTheme } from "@/lib/theme";

// The page knows which look is on, so there is nothing to remember here.
const LEADS_TO = (
  <>
    <span className="dark:hidden">Dark mode</span>
    <span className="hidden dark:inline">Light mode</span>
  </>
);

/** Shows the look it leads to, and says so on hover. */
export function ThemeSwitch() {
  return (
    <Tooltip says={LEADS_TO}>
      <Button variant="ghost" size="icon" onClick={switchTheme}>
        <MoonIcon aria-hidden className="text-violet dark:hidden" />
        <SunIcon aria-hidden className="hidden text-amber dark:block" />
        <span className="sr-only">{LEADS_TO}</span>
      </Button>
    </Tooltip>
  );
}
