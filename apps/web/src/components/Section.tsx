import type { LucideIcon } from "lucide-react";
import { type ReactNode, useId } from "react";
import { Card, CardContent } from "@/components/ui/card";

interface Props {
  title: string;
  icon: LucideIcon;
  colour: string; // the icon's
  children: ReactNode;
}

/** One part of a page, on a card of its own. */
export function Section({ title, icon: Icon, colour, children }: Props) {
  const id = useId();
  return (
    <Card role="region" aria-labelledby={id} className="gap-4">
      <h2 id={id} className="flex items-center gap-2.5 px-(--card-spacing) text-base font-semibold">
        <Icon aria-hidden className={`size-5 ${colour}`} />
        {title}
      </h2>
      <CardContent>{children}</CardContent>
    </Card>
  );
}
