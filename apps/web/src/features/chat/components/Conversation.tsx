import { useRef } from "react";
import type { DraftedClaim } from "@/features/claim/types";
import { useAsk } from "../api/chat";
import { useLatestInView } from "../hooks/useLatestInView";
import type { Chat } from "../types";
import { examples } from "../words";
import { AskForm } from "./AskForm";
import { CopilotBubble } from "./Bubble";
import { Exchange } from "./Exchange";

interface Props {
  claim: DraftedClaim;
  chat: Chat;
  typed: string;
  onType: (question: string) => void;
}

/** What was asked so far, and below it, always in reach, the field for the next question. */
export function Conversation({ claim, chat, typed, onType }: Props) {
  const ask = useAsk(claim.id);
  const list = useRef<HTMLDivElement>(null);
  const { open, left, questions } = chat;
  const latest = questions.at(-1);
  const isBusy = ask.isPending || Boolean(latest?.waiting);
  const canAsk = open && left > 0 && !isBusy;

  useLatestInView(list, latest?.id);

  return (
    <>
      <div ref={list} className="relative grid min-h-0 gap-6 overflow-y-auto border-t p-4">
        {questions.map((question) => (
          <Exchange
            key={question.id}
            claim={claim}
            question={question}
            onRepeat={canAsk && question === latest ? () => ask.mutate(question.question) : null}
          />
        ))}
        {questions.length === 0 && (
          <CopilotBubble>
            <p>
              What would you like to know about this claim? Every sentence of an answer comes with
              the words it rests on.
            </p>
          </CopilotBubble>
        )}
      </div>
      {open && (
        <div className="border-t p-4">
          <AskForm
            examples={questions.length === 0 ? examples(claim) : []}
            isBusy={isBusy}
            left={left}
            problem={ask.error?.message}
            question={typed}
            onType={onType}
            onAsk={ask.mutateAsync}
          />
        </div>
      )}
    </>
  );
}
