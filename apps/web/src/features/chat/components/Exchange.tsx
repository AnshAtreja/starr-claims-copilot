import { ChevronDownIcon, HistoryIcon } from "lucide-react";
import { useEffect, useRef } from "react";
import { IconText } from "@/components/IconText";
import { Button } from "@/components/ui/button";
import { Spinner } from "@/components/ui/spinner";
import type { DraftedClaim } from "@/features/claim/types";
import { moment } from "@/lib/format";
import type { Question } from "../types";
import { AnswerText } from "./AnswerText";

interface Props {
  claim: DraftedClaim;
  question: Question;
  isLatest: boolean;
  isMine: boolean; // asked just now, on this screen
  onRepeat: (() => void) | null; // null: it cannot be asked again now
}

/** One question and what came of it. The latest is open, the earlier ones fold away. */
export function Exchange({ claim, question, isLatest, isMine, onRepeat }: Props) {
  const { id, asked_by, asked_at, waiting, answer, outdated } = question;
  const here = useRef<HTMLDetailsElement>(null);

  useEffect(() => {
    if (isMine && !waiting) here.current?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [isMine, waiting]);

  const again = onRepeat && (
    <Button variant="outline" onClick={onRepeat}>
      Ask again
    </Button>
  );
  return (
    <details ref={here} open={isLatest} className="group border-b pb-3">
      <summary className="-mx-2 flex list-none items-start justify-between gap-4 rounded-md px-2 py-1.5 hover:bg-muted">
        <span>
          <span className="font-semibold">{question.question}</span>
          <span className="block text-muted-foreground">
            {asked_by}, <time dateTime={asked_at}>{moment(asked_at)}</time>
          </span>
        </span>
        <ChevronDownIcon
          aria-hidden
          className="mt-0.5 size-4 opacity-60 transition-transform group-open:rotate-180"
        />
      </summary>
      <div aria-live="polite" className="mt-2 grid gap-3">
        {waiting && (
          <p className="flex items-center gap-2 text-muted-foreground">
            <Spinner /> Looking through the claim
          </p>
        )}
        {outdated && (
          <div className="flex flex-wrap items-center justify-between gap-3">
            <IconText icon={HistoryIcon} colour="text-amber">
              The draft has been worked out again since.
            </IconText>
            {again}
          </div>
        )}
        {answer && <AnswerText id={id} claim={claim} answer={answer} />}
        {!waiting && !answer && (
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p>The copilot could not answer this just now.</p>
            {again}
          </div>
        )}
      </div>
    </details>
  );
}
