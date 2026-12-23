import { Button as ButtonPrimitive } from "@base-ui/react/button";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "cn";
import { Spinner } from "@/components/ui/spinner";

/** Also for a link that should look like a button. */
export const buttonVariants = cva(
  "inline-flex shrink-0 items-center justify-center rounded-md border border-transparent bg-clip-padding text-sm font-medium whitespace-nowrap transition-all outline-none select-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 active:not-aria-[haspopup]:translate-y-px disabled:pointer-events-none disabled:opacity-50 [&_svg]:pointer-events-none [&_svg]:shrink-0 [&_svg:not([class*='size-'])]:size-4",
  {
    variants: {
      variant: {
        default: "bg-primary text-primary-foreground hover:bg-primary/90",
        outline:
          "border-border bg-card shadow-xs hover:bg-muted dark:border-input dark:bg-input/30 dark:hover:bg-input/50",
        ghost: "hover:bg-muted aria-expanded:bg-muted",
      },
      size: { default: "h-9 gap-1.5 px-2.5", icon: "size-9", "icon-sm": "size-8" },
    },
    defaultVariants: { variant: "default", size: "default" },
  },
);

type Props = ButtonPrimitive.Props & VariantProps<typeof buttonVariants> & { busy?: boolean };

/** A busy button shows it, and cannot be pressed again. */
export function Button({
  className,
  variant,
  size,
  busy = false,
  disabled,
  children,
  ...props
}: Props) {
  return (
    <ButtonPrimitive
      className={cn(buttonVariants({ variant, size, className }))}
      disabled={busy || disabled}
      aria-busy={busy}
      {...props}
    >
      {busy && <Spinner />}
      {children}
    </ButtonPrimitive>
  );
}
