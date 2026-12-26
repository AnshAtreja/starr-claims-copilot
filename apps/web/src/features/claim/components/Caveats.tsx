import { InfoIcon } from "lucide-react";
import { IconText } from "@/components/IconText";
import { caveatsOf } from "../caveats";
import type { DraftedClaim } from "../types";
import { ReadAgain } from "./ReadAgain";

/** What the officer should know before they trust the amount. It stands next to it on purpose. */
export function Caveats({ claim }: { claim: DraftedClaim }) {
  const caveats = caveatsOf(claim);
  const canBeReadAgain = claim.unanswered && ["ready", "in_review"].includes(claim.status);
  if (caveats.length === 0 && !canBeReadAgain) return null;
  return (
    <div className="grid gap-3 rounded-lg bg-muted p-4">
      <h3 className="font-semibold">
        <IconText icon={InfoIcon} colour="text-blue">
          Keep in mind
        </IconText>
      </h3>
      {caveats.length > 0 && (
        <ul className="grid gap-1 wrap-anywhere">
          {caveats.map((caveat) => (
            <li key={caveat}>{caveat}</li>
          ))}
        </ul>
      )}
      {canBeReadAgain && (
        <>
          <p>
            A service that the copilot needs was away while it read this claim. Once it is back,
            have the claim read again: you get a new draft.
          </p>
          <ReadAgain claimId={claim.id} hasDraft />
        </>
      )}
    </div>
  );
}
