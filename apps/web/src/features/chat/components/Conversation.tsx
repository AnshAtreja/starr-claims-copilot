import { useEffect, useRef } from "react";
import type { DraftedClaim } from "@/features/claim/types";
import { useAsk } from "../api/chat";
import type { Chat } from "../types";
import { examples } from "../words";
import { AskForm } from "./AskForm";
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

  // The latest question goes to the top of the list, so that its answer has all the room there is.
  useEffect(() => {
    const last = list.current?.lastElementChild;
    if (last instanceof HTMLElement) list.current?.scrollTo({ top: last.offsetTop });
  }, [latest?.id, latest?.waiting]);

  return (
    <>
      {questions.length > 0 && (
        <div ref={list} className="relative min-h-0 divide-y overflow-y-auto border-t px-4">
          {questions.map((question) => (
            <Exchange
              // The one before it folds away at once: the list then scrolls to where the latest is.
              key={question === latest ? "latest-" + question.id : question.id}
              claim={claim}
              question={question}
              isLatest={question === latest}
              onRepeat={canAsk ? () => ask.mutate(question.question) : null}
            />
          ))}
        </div>
      )}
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
