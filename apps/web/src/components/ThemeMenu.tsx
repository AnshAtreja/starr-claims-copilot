import { MonitorIcon, MoonIcon, SunIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { type Theme, useTheme } from "@/lib/theme";

const LOOKS = {
  light: { name: "Light", Icon: SunIcon, colour: "text-amber" },
  dark: { name: "Dark", Icon: MoonIcon, colour: "text-violet" },
  system: { name: "As the computer is set", Icon: MonitorIcon, colour: "text-blue" },
};

export function ThemeMenu() {
  const { theme, choose } = useTheme();
  const { Icon, colour } = LOOKS[theme];
  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        render={<Button variant="ghost" size="icon" aria-label="Light or dark" />}
      >
        <Icon className={colour} />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        <DropdownMenuRadioGroup value={theme} onValueChange={(next: Theme) => choose(next)}>
          {Object.entries(LOOKS).map(([value, { name, Icon, colour }]) => (
            <DropdownMenuRadioItem key={value} value={value}>
              <Icon className={colour} /> {name}
            </DropdownMenuRadioItem>
          ))}
        </DropdownMenuRadioGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
