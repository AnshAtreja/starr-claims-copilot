import { MessageCircleQuestionMarkIcon } from "lucide-react";
import type { Ref } from "react";
import { Button } from "@/components/ui/button";
import { Tooltip } from "@/components/ui/tooltip";
import { Spinner } from "@/components/ui/spinner";
import { useChat } from "../api/chat";

interface Props {
  claimId: string;
  isOpen: boolean;
  onToggle: () => void;
  ref: Ref<HTMLButtonElement>;
}

/** Opens and closes the chat. It says how much was asked so far, and whether an answer is on its way.
 * Where nobody can ask and nobody has asked, there is no such button. */
export function AskButton({ claimId, isOpen, onToggle, ref }: Props) {
  const chat = useChat(claimId);
  const questions = chat.data?.questions ?? [];
  if (chat.isPending || (chat.data && !chat.data.open && questions.length === 0)) return null;
  const isWaiting = questions.some((question) => question.waiting);
  return (
    <Tooltip says="Ask the copilot about this claim's papers, policy and amounts">
      <Button
        ref={ref}
        variant="outline"
        aria-expanded={isOpen}
        onClick={onToggle}
        className="aria-expanded:bg-accent"
      >
        {isWaiting ? (
          <Spinner />
        ) : (
          <MessageCircleQuestionMarkIcon aria-hidden className="text-blue" />
        )}
        <span className="@max-lg:sr-only">Ask about this claim</span>{" "}
        {questions.length > 0 && (
          <span className="money font-normal text-muted-foreground">
            {questions.length} <span className="sr-only">asked so far</span>
          </span>
        )}
      </Button>
    </Tooltip>
  );
}
