import { CircleCheckIcon, CircleIcon } from "lucide-react";
import { Card, CardContent } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { Spinner } from "@/components/ui/spinner";
import { BackToQueue } from "@/features/queue/components/BackToQueue";
import type { Claim } from "../types";
import { CouldNotRead } from "./CouldNotRead";
import { DeleteClaim } from "./DeleteClaim";
import { DeletedNote } from "./DeletedNote";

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
  const done = STAGES.findIndex(([stage]) => stage === claim.stage) + 1;
  return (
    <div className="mx-auto grid max-w-xl justify-items-start gap-2 p-4 sm:p-6">
      <BackToQueue className="-ml-2.5" />
      <Card className="w-full">
        <CardContent className="gap-5">
          <div className="flex items-center justify-between gap-4">
            <h1 className="text-2xl font-semibold">{claim.external_id}</h1>
            <DeleteClaim claim={claim} />
          </div>
          {claim.status === "failed" && <CouldNotRead claim={claim} />}
          {claim.status === "deleted" && <DeletedNote claimId={claim.id} />}
          {(claim.status === "received" || claim.status === "processing") && (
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
