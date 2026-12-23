import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

interface Props {
  icon: LucideIcon;
  colour: string;
  children: ReactNode;
}

/** Words with their icon, which stands by the first line. It has the colour; the words say it all. */
export function IconText({ icon: Icon, colour, children }: Props) {
  return (
    <span className="inline-flex items-baseline gap-1.5">
      <Icon aria-hidden className={`h-lh w-4 self-start ${colour}`} />
      {children}
    </span>
  );
}
