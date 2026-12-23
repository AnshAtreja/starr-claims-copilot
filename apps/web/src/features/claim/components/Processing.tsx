import { Button } from "@/components/ui/Button";
import { Notice } from "@/components/ui/Notice";
import { useRetry } from "../api/claim";
import type { Claim } from "../types";

/** What the copilot does with a claim before there is a draft, in this order. */
const STAGES = [
  ["normalise", "Straighten the pages"],
  ["ocr", "Find the text"],
  ["classify", "Tell the documents apart"],
  ["extract", "Read the documents"],
  ["resolve", "Compare them with each other"],
  ["member", "Look up the policy"],
  ["fraud", "Look for signs of fraud"],
  ["adjudicate", "Apply the policy"],
] as const;

export function Processing({ claim }: { claim: Claim }) {
  const retry = useRetry(claim.id);
  const done = STAGES.findIndex(([stage]) => stage === claim.stage) + 1;
  return (
    <div className="px-4 py-4 sm:px-6">
      <div className="grid max-w-xl gap-5 rounded-paper bg-sheet p-8">
        <h1 className="text-title font-semibold font-stretch-semi-expanded">{claim.external_id}</h1>
        {claim.status === "failed" ? (
          <>
            <Notice tone="problem">
              This claim could not be read. {claim.error && `${claim.error}.`}
            </Notice>
            {retry.isError && <Notice tone="problem">{retry.error.message}</Notice>}
            <Button
              className="justify-self-start"
              busy={retry.isPending}
              onClick={() => retry.mutate()}
            >
              Read it again
            </Button>
          </>
        ) : (
          <>
            <p role="status">
              {claim.status === "received"
                ? "Waiting for its turn to be read."
                : "Being read. The draft will appear here by itself."}
            </p>
            <progress
              value={claim.progress}
              max={100}
              aria-label="Progress"
              className="h-2 w-full appearance-none overflow-hidden rounded-control bg-rule [&::-moz-progress-bar]:bg-ink [&::-webkit-progress-bar]:bg-rule [&::-webkit-progress-value]:bg-ink"
            >
              {claim.progress}%
            </progress>
            <ol className="grid gap-1">
              {STAGES.map(([stage, name], index) => (
                <li key={stage} className={index < done ? "" : "text-soft"}>
                  <span aria-hidden className="inline-block w-6">
                    {index < done && "✓"}
                  </span>
                  {name}
                  {index < done && <span className="sr-only"> (done)</span>}
                </li>
              ))}
            </ol>
          </>
        )}
      </div>
    </div>
  );
}
