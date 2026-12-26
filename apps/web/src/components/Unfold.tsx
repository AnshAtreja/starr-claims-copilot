import type { ReactNode } from "react";
import { Collapsible, CollapsiblePanel } from "@/components/ui/collapsible";

/** Unfolds when something else on the page opens it. While it folds away it can no longer be used. */
export function Unfold({ isOpen, children }: { isOpen: boolean; children: ReactNode }) {
  return (
    <Collapsible open={isOpen}>
      <CollapsiblePanel inert={!isOpen}>{children}</CollapsiblePanel>
    </Collapsible>
  );
}
