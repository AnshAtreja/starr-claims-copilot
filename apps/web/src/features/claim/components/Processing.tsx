import { CircleCheckIcon, CircleIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Notice } from "@/components/Notice";
import { Card, CardContent } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { Spinner } from "@/components/ui/spinner";
import { useRetry } from "../api/claim";
import type { Claim } from "../types";

/** What the copilot does with a claim before there is a draft, in this order. */
const STAGES = [
  ["normalise", "Straighten the pages"],
  ["ocr", "Find the text"],
  ["classify", "Tell the documents apart"],
  ["extract", "Read the documents"],
  ["hindi", "Put pages in Hindi into English"],
  ["resolve", "Compare them with each other"],
  ["member", "Look up the policy"],
  ["fraud", "Look for signs of fraud"],
  ["adjudicate", "Apply the policy"],
] as const;

export function Processing({ claim }: { claim: Claim }) {
  const retry = useRetry(claim.id);
  const done = STAGES.findIndex(([stage]) => stage === claim.stage) + 1;
  return (
    <div className="mx-auto max-w-xl p-4 sm:p-6">
      <Card>
        <CardContent className="gap-5">
          <h1 className="text-2xl font-semibold">{claim.external_id}</h1>
          {claim.status === "failed" ? (
            <>
              <Notice tone="problem">
                This claim could not be read. {claim.error && `${claim.error}.`}
              </Notice>
              {retry.isError && <Notice tone="problem">{retry.error.message}</Notice>}
              <Button
                variant="outline"
                className="self-start"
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
              <Progress value={claim.progress} aria-label="Progress" />
              <ol className="grid gap-2">
                {STAGES.map(([stage, name], index) => (
                  <Stage
                    key={stage}
                    name={name}
                    isDone={index < done}
                    isNow={index === done && claim.status === "processing"}
                  />
                ))}
              </ol>
            </>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

function Stage({ name, isDone, isNow }: { name: string; isDone: boolean; isNow: boolean }) {
  if (isDone) {
    return (
      <li className="flex items-center gap-2.5">
        <CircleCheckIcon aria-hidden className="size-4 text-green" />
        {name} <span className="sr-only">(done)</span>
      </li>
    );
  }
  return (
    <li className="flex items-center gap-2.5 text-muted-foreground">
      {isNow ? <Spinner className="text-blue" /> : <CircleIcon aria-hidden className="size-4" />}
      {name}
    </li>
  );
}
