import { CloudOffIcon, HistoryIcon } from "lucide-react";
import { useEffect, useState } from "react";
import { IconText } from "@/components/IconText";
import { Button } from "@/components/ui/button";
import type { DraftedClaim } from "@/features/claim/types";
import { moment } from "@/lib/format";
import { useTyping } from "../hooks/useTyping";
import type { Question } from "../types";
import { doingNow, wordsOf } from "../words";
import { AnswerRest } from "./AnswerRest";
import { CopilotBubble, OfficerBubble } from "./Bubble";
import { Statements } from "./Statements";
import { Steps } from "./Steps";

interface Props {
  claim: DraftedClaim;
  question: Question;
  onRepeat: (() => void) | null; // null: it cannot be asked again now
}

const LONG_MS = 20_000; // most answers are there within ten seconds

/** One question, and what came of it or is coming. */
export function Exchange({ claim, question, onRepeat }: Props) {
  const { id, asked_by, asked_at, waiting, steps, so_far, answer, outdated } = question;
  const [wasWaiting] = useState(waiting); // then somebody sees the answer come
  const statements = answer?.statements ?? so_far;
  const words = statements.reduce((sum, { text }) => sum + wordsOf(text).length, 0);
  const shown = useTyping(words, wasWaiting);
  const isTyping = shown < words;
  const now = isTyping ? "Writing the answer" : waiting ? doingNow(steps.at(-1)) : null;
  const again = onRepeat && (
    <Button variant="outline" onClick={onRepeat}>
      Ask again
    </Button>
  );
  return (
    <div className="grid gap-4">
      <OfficerBubble
        by={
          <>
            {asked_by}, <time dateTime={asked_at}>{moment(asked_at)}</time>
          </>
        }
      >
        {question.question}
      </OfficerBubble>
      <CopilotBubble>
        <div aria-live="polite" aria-busy={isTyping} className="grid gap-3">
          {(now ?? steps.length > 0) && <Steps steps={steps} papers={claim.pages} now={now} />}
          <Statements id={id} claim={claim} statements={statements} words={shown} />
          {waiting && <LongWait />}
          {answer && !isTyping && <AnswerRest id={id} claim={claim} answer={answer} />}
          {outdated && !isTyping && (
            <div className="flex flex-wrap items-center justify-between gap-3">
              <IconText icon={HistoryIcon} colour="text-amber">
                The draft has been worked out again since.
              </IconText>
              {again}
            </div>
          )}
          {!waiting && !answer && (
            <div className="flex flex-wrap items-center justify-between gap-3">
              <IconText icon={CloudOffIcon} colour="text-amber">
                The AI service did not answer.
                {again && " Your question is kept: ask again in a minute."}
              </IconText>
              {again}
            </div>
          )}
        </div>
      </CopilotBubble>
    </div>
  );
}

/** The copilot asks a second model when the first is silent, which can take a few minutes: nobody
 * should have to guess whether to wait for it. */
function LongWait() {
  const [isLong, setLong] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setLong(true), LONG_MS);
    return () => clearTimeout(timer);
  }, []);
  if (!isLong) return null;
  return (
    <p className="appear text-muted-foreground">
      This takes longer than usual. You can go on with the claim: the answer appears here.
    </p>
  );
}
