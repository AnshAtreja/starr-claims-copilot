import { useCallback, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { AskButton } from "@/features/chat/components/AskButton";
import { ClaimChat } from "@/features/chat/components/ClaimChat";
import { Drawer } from "@/components/ui/drawer";
import { DecisionBar } from "@/features/decision/components/DecisionBar";
import type { DecisionForm } from "@/features/decision/hooks/useDecisionForm";
import { useEndInView } from "../hooks/useEndInView";
import type { DraftedClaim } from "../types";

interface Props {
  claim: DraftedClaim;
  form: DecisionForm;
  isChatOpen: boolean;
  onChat: (isOpen: boolean) => void;
}

/** Always in sight at the foot of the claim: the decision and, when it is opened, the chat, which
 * slides up from behind it. On a phone there is no room for both, so the chat covers the decision
 * until it is closed. The papers stay in sight, whichever is open. */
export function ClaimFoot({ claim, form, isChatOpen, onChat }: Props) {
  const foot = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  // While the decision form unfolds or folds away there are two of them, and the new one counts.
  const setButton = useCallback((shown: HTMLButtonElement) => {
    button.current = shown;
    return () => {
      if (button.current === shown) button.current = null;
    };
  }, []);
  const [typed, setTyped] = useState(""); // stays while the chat is closed
  useEndInView(foot);

  function close() {
    flushSync(() => onChat(false)); // brings the button back, which then has the focus again
    button.current?.focus({ preventScroll: true });
  }

  return (
    <div
      ref={foot}
      className="sticky bottom-0 z-10 -mx-4 mt-auto -mb-4 bg-linear-to-t from-background from-70% to-transparent px-4 pb-4 sm:-mx-6 sm:-mb-6 sm:px-6 sm:pb-6"
    >
      {/* 100% is the height of this foot: beside the papers the chat ends above the decision. */}
      <Drawer
        isOpen={isChatOpen}
        className="inset-x-4 bottom-4 max-h-[calc(100dvh-var(--away)-var(--papers)-1.5rem)] sm:inset-x-6 sm:bottom-[calc(100%+0.75rem)] sm:max-h-[calc(100dvh-var(--away)-var(--papers)-100%-1.5rem)] lg:max-h-[calc(100dvh-var(--away)-var(--top-bar)-100%-1.5rem)] beside:max-lg:bottom-4 beside:max-lg:max-h-[calc(100dvh-var(--away)-1.5rem)]"
      >
        <ClaimChat claim={claim} typed={typed} onType={setTyped} onClose={close} />
      </Drawer>
      <DecisionBar
        claim={claim}
        form={form}
        // Under the chat it can no longer be used, but it is there until the chat has covered it.
        className={
          isChatOpen
            ? "max-sm:invisible max-sm:[transition:visibility_0s_250ms] beside:max-lg:invisible beside:max-lg:[transition:visibility_0s_250ms]"
            : ""
        }
        aside={
          <AskButton
            ref={setButton}
            claimId={claim.id}
            isOpen={isChatOpen}
            onToggle={() => (isChatOpen ? close() : onChat(true))}
          />
        }
      />
    </div>
  );
}
