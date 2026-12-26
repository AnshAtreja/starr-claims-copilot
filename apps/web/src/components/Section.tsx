import type { LucideIcon } from "lucide-react";
import { type ReactNode, useId } from "react";
import { Hint } from "@/components/Hint";
import { Card, CardContent } from "@/components/ui/card";

interface Props {
  title: string;
  icon: LucideIcon;
  colour: string; // the icon's
  hint?: ReactNode; // what this part is for, where its title does not say it
  children: ReactNode;
}

/** One part of a page, on a card of its own. */
export function Section({ title, icon: Icon, colour, hint, children }: Props) {
  const id = useId();
  return (
    <Card role="region" aria-labelledby={id} className="gap-4">
      <div className="flex items-center gap-2 px-(--card-spacing)">
        <h2 id={id} className="flex items-center gap-2.5 text-base font-semibold">
          <Icon aria-hidden className={`size-5 ${colour}`} />
          {title}
        </h2>
        {hint && <Hint about={title}>{hint}</Hint>}
      </div>
      <CardContent>{children}</CardContent>
    </Card>
  );
}
