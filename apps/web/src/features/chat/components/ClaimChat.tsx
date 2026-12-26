import { MessageCircleQuestionMarkIcon, XIcon } from "lucide-react";
import { useEffect, useId, useRef } from "react";
import { IconButton } from "@/components/IconButton";
import { CouldNotLoad } from "@/components/CouldNotLoad";
import type { DraftedClaim } from "@/features/claim/types";
import { useChat } from "../api/chat";
import { Conversation } from "./Conversation";

interface Props {
  claim: DraftedClaim;
  typed: string; // the next question, as far as it is written
  onType: (question: string) => void;
  onClose: () => void;
}

/** Questions about one claim, on a card over its working. The papers stay in sight beside it, because
 * the words an answer rests on lead to their place there. Everybody who opens the claim sees them. */
export function ClaimChat({ claim, typed, onType, onClose }: Props) {
  const title = useId();
  const card = useRef<HTMLElement>(null);
  const chat = useChat(claim.id);

  // Ready to type, except where the field would bring up a keyboard over the claim.
  useEffect(() => {
    const field = card.current?.querySelector<HTMLElement>("textarea:enabled");
    const types = window.matchMedia("(hover: hover)").matches;
    (field && types ? field : card.current)?.focus({ preventScroll: true });
  }, []);

  useEffect(() => {
    const closeOnEscape = ({ key, isComposing }: KeyboardEvent) => {
      if (key === "Escape" && !isComposing) onClose();
    };
    document.addEventListener("keydown", closeOnEscape);
    return () => document.removeEventListener("keydown", closeOnEscape);
  }, [onClose]);

  return (
    <section
      ref={card}
      tabIndex={-1}
      aria-labelledby={title}
      className="flex min-h-0 flex-col rounded-xl border bg-popover shadow-lg outline-none"
    >
      <div className="flex items-center justify-between gap-3 p-2 pl-4">
        <h2 id={title} className="flex items-center gap-2.5 text-base font-semibold">
          <MessageCircleQuestionMarkIcon aria-hidden className="size-5 text-blue" />
          Ask about this claim
        </h2>
        <IconButton label="Close the chat" onClick={onClose}>
          <XIcon />
        </IconButton>
      </div>
      {chat.isError && !chat.data && (
        <div className="p-4 pt-0">
          <CouldNotLoad
            what="What was asked so far"
            why={chat.error.message}
            isTrying={chat.isFetching}
            onRetry={chat.refetch}
          />
        </div>
      )}
      {chat.data && <Conversation claim={claim} chat={chat.data} typed={typed} onType={onType} />}
    </section>
  );
}
