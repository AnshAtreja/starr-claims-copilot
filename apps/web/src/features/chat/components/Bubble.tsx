import { MessageCircleQuestionMarkIcon } from "lucide-react";
import type { ReactNode } from "react";

/** What an officer says: on the right. */
export function OfficerBubble({ children, by }: { children: ReactNode; by: ReactNode }) {
  return (
    <div className="ml-auto grid max-w-[85%] justify-items-end gap-1">
      <p className="rounded-2xl rounded-br-sm bg-primary px-3.5 py-2 break-words whitespace-pre-wrap text-primary-foreground">
        {children}
      </p>
      <p className="text-xs text-muted-foreground">{by}</p>
    </div>
  );
}

/** What the copilot says: on the left. */
export function CopilotBubble({ children }: { children: ReactNode }) {
  return (
    <div className="flex items-start gap-2.5">
      <span
        aria-hidden
        className="grid size-8 shrink-0 place-items-center rounded-full border bg-card max-sm:hidden"
      >
        <MessageCircleQuestionMarkIcon className="size-4 text-blue" />
      </span>
      <div className="grid max-w-[95%] min-w-0 gap-3 rounded-2xl rounded-tl-sm bg-secondary px-3.5 py-3">
        {children}
      </div>
    </div>
  );
}
