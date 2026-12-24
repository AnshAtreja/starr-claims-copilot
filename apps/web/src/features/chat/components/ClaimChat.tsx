import { MessageCircleQuestionMarkIcon } from "lucide-react";
import { Section } from "@/components/Section";
import type { DraftedClaim } from "@/features/claim/types";
import { useAsk, useChat } from "../api/chat";
import { examples } from "../words";
import { AskForm } from "./AskForm";
import { Exchange } from "./Exchange";

const HEAD = {
  title: "Ask about this claim",
  icon: MessageCircleQuestionMarkIcon,
  colour: "text-blue",
};

/** Questions about one claim, answered from its papers, the policy and the working, and each answer
 * with the words it rests on. Everybody who opens the claim sees them. */
export function ClaimChat({ claim }: { claim: DraftedClaim }) {
  const chat = useChat(claim.id);
  const ask = useAsk(claim.id);
  if (chat.isPending) return null;
  if (chat.isError) return <Section {...HEAD}>{chat.error.message}</Section>;
  const { open, left, questions } = chat.data;
  if (!open && questions.length === 0) return null;
  const latest = questions.at(-1);
  const isBusy = ask.isPending || Boolean(latest?.waiting);
  const canAsk = open && left > 0 && !isBusy;
  return (
    <Section {...HEAD}>
      {questions.map((question) => (
        <Exchange
          key={question.id}
          claim={claim}
          question={question}
          isLatest={question === latest}
          isMine={question.id === ask.data?.id}
          onRepeat={canAsk ? () => ask.mutate(question.question) : null}
        />
      ))}
      {open && (
        <AskForm
          examples={questions.length === 0 ? examples(claim) : []}
          isBusy={isBusy}
          left={left}
          problem={ask.error?.message}
          onAsk={ask.mutateAsync}
        />
      )}
    </Section>
  );
}
