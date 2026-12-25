import { cn } from "cn";
import { EyeIcon, EyeOffIcon } from "lucide-react";
import type { ComponentProps } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

interface Props extends Omit<ComponentProps<typeof Input>, "type"> {
  isShown: boolean;
  onShow: (isShown: boolean) => void;
}

/** A password that can be read while it is typed. While it shows, the field is an ordinary one for
 * the browser, so its spell checker and its capital letters have to be told to stay out of it. */
export function PasswordInput({ isShown, onShow, className, ...props }: Props) {
  const Icon = isShown ? EyeOffIcon : EyeIcon;
  return (
    <div className="relative">
      <Input
        type={isShown ? "text" : "password"}
        spellCheck={false}
        autoCapitalize="none"
        autoCorrect="off"
        className={cn("pr-12", className)}
        {...props}
      />
      <Button
        variant="ghost"
        size="icon"
        aria-label="Show password"
        aria-pressed={isShown}
        onClick={() => onShow(!isShown)}
        className="absolute inset-y-0 right-1 my-auto text-muted-foreground hover:text-foreground"
      >
        <Icon />
      </Button>
    </div>
  );
}
