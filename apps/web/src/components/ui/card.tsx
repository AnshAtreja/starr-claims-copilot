import { cn } from "cn";
import type { ComponentProps } from "react";

interface Props extends ComponentProps<"div"> {
  size?: "default" | "sm";
}

export function Card({ className, size = "default", ...props }: Props) {
  return (
    <div
      data-size={size}
      className={cn(
        "flex flex-col gap-(--card-spacing) overflow-hidden rounded-xl bg-card py-(--card-spacing) text-sm text-card-foreground shadow-xs ring-1 ring-foreground/10 [--card-spacing:--spacing(6)] data-[size=sm]:[--card-spacing:--spacing(4)]",
        className,
      )}
      {...props}
    />
  );
}

export function CardContent({ className, ...props }: ComponentProps<"div">) {
  return <div className={cn("flex flex-col gap-3 px-(--card-spacing)", className)} {...props} />;
}
