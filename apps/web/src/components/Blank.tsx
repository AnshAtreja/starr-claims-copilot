import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

interface Props {
  icon: LucideIcon;
  colour: string; // the icon's
  title: ReactNode;
  children: ReactNode; // what can be done about it
}

/** What stands where there is nothing to show. */
export function Blank({ icon: Icon, colour, title, children }: Props) {
  return (
    <div className="grid justify-items-center gap-4 px-6 py-16 text-center">
      <Icon aria-hidden className={`size-8 ${colour}`} />
      <div className="text-lg font-medium">{title}</div>
      {children}
    </div>
  );
}
