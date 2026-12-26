import { cn } from "cn";
import { CloudOffIcon, HistoryIcon } from "lucide-react";
import { useState } from "react";
import { IconText } from "@/components/IconText";
import { Button } from "@/components/ui/button";
import {
  Collapsible,
  CollapsibleChevron,
  CollapsiblePanel,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import type { DraftedClaim } from "@/features/claim/types";
import { moment } from "@/lib/format";
import type { Question } from "../types";
import { AnswerText } from "./AnswerText";
import { Waiting } from "./Waiting";

interface Props {
  claim: DraftedClaim;
  question: Question;
  isLatest: boolean;
  onRepeat: (() => void) | null; // null: it cannot be asked again now
}

/** One question and what came of it. The latest is open, the earlier ones fold away. */
export function Exchange({ claim, question, isLatest, onRepeat }: Props) {
  const { id, asked_by, asked_at, waiting, answer, outdated } = question;
  const [wasWaiting] = useState(waiting); // then the answer comes up while somebody looks
  const again = onRepeat && (
    <Button variant="outline" onClick={onRepeat}>
      Ask again
    </Button>
  );
  return (
    <Collapsible defaultOpen={isLatest} className="py-2">
      <CollapsibleTrigger className="-mx-2 flex w-[calc(100%+1rem)] items-start justify-between gap-4 rounded-md px-2 py-1.5 hover:bg-muted">
        <span>
          <span className="font-semibold">{question.question}</span>
          <span className="block text-muted-foreground">
            {asked_by}, <time dateTime={asked_at}>{moment(asked_at)}</time>
          </span>
        </span>
        <CollapsibleChevron className="mt-0.5 opacity-60" />
      </CollapsibleTrigger>
      <CollapsiblePanel hiddenUntilFound>
        <div aria-live="polite" className="grid gap-3 pt-2 pb-2">
          {waiting && <Waiting />}
          {outdated && (
            <div className="flex flex-wrap items-center justify-between gap-3">
              <IconText icon={HistoryIcon} colour="text-amber">
                The draft has been worked out again since.
              </IconText>
              {again}
            </div>
          )}
          {answer && (
            <div className={cn("grid gap-3", wasWaiting && "appear")}>
              <AnswerText id={id} claim={claim} answer={answer} />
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
      </CollapsiblePanel>
    </Collapsible>
  );
}
