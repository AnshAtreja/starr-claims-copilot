import { RotateCcwIcon } from "lucide-react";
import { useState } from "react";
import { Confirm } from "@/components/Confirm";
import { Button } from "@/components/ui/button";
import { Notice } from "@/components/Notice";
import { useRetry } from "../api/claim";

interface Props {
  claimId: string;
  hasDraft?: boolean; // which goes away: that is worth a question
}

/** Has the claim read once more. The page then shows how far that is, and the new draft. */
export function ReadAgain({ claimId, hasDraft = false }: Props) {
  const [isAsking, setAsking] = useState(false);
  const retry = useRetry(claimId);
  return (
    <div className="grid justify-items-start gap-2">
      <Button
        variant="outline"
        busy={retry.isPending}
        onClick={() => (hasDraft ? setAsking(true) : retry.mutate())}
      >
        {!retry.isPending && <RotateCcwIcon aria-hidden className="text-blue" />} Read it again
      </Button>
      <Confirm
        isOpen={isAsking}
        title="Read this claim again?"
        about="The draft you see is taken back. Until the new one is there, the claim cannot be decided."
        yes="Read it again"
        onYes={() => {
          setAsking(false);
          retry.mutate();
        }}
        onNo={() => setAsking(false)}
      />
      {retry.isError && <Notice tone="problem">{retry.error.message}</Notice>}
    </div>
  );
}
