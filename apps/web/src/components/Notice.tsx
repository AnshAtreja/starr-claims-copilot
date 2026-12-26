import { CircleAlertIcon, CircleCheckIcon } from "lucide-react";
import type { ReactNode } from "react";

const LOOKS = {
  problem: { role: "alert", Icon: CircleAlertIcon, colour: "text-red" },
  done: { role: "status", Icon: CircleCheckIcon, colour: "text-green" },
};

/** Something the officer must know now. Screen readers announce it when it appears. */
export function Notice({ tone, children }: { tone: keyof typeof LOOKS; children: ReactNode }) {
  const { role, Icon, colour } = LOOKS[tone];
  return (
    <div role={role} className="flex appear gap-2.5 rounded-lg border bg-card px-4 py-3 text-sm">
      <Icon aria-hidden className={`h-lh w-4 ${colour}`} />
      <div>{children}</div>
    </div>
  );
}
