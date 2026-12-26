import { HospitalIcon } from "lucide-react";
import { useState } from "react";
import { Notice } from "@/components/Notice";
import { Section } from "@/components/Section";
import { Button } from "@/components/ui/button";
import { useNetworkAnswer } from "../api/claim";
import type { DraftedClaim } from "../types";

const RULE = "NON_NETWORK_CO_PAY";

const HEAD = {
  title: "Hospital network",
  icon: HospitalIcon,
  colour: "text-teal",
  hint: (
    <p>
      A hospital in the network has a contract with the insurer. Outside it, the member may have to
      pay a share of the bill.
    </p>
  ),
};

const SAID_BY = {
  sender: "The claim came in marked so.",
  officer: "An officer said so on this claim.",
  hospital: "Officers have said so about this hospital.",
};

/** Whether the hospital is in the insurer's network: a question while nobody has said, then a fact
 * that can be corrected until the claim is decided. Only where the rules look at it. */
export function HospitalNetwork({ claim }: { claim: DraftedClaim }) {
  const [isChanging, setChanging] = useState(false);
  const { draft, adjudication, network, network_from, status } = claim;
  const working = [...(adjudication?.steps ?? []), ...(adjudication?.findings ?? [])];
  if (draft.decision === "reject" || !working.some(({ rule_id }) => rule_id === RULE)) return null;
  const hospital = claim.fields.find(({ name }) => name === "hospital")?.value ?? "The hospital";
  const isOpen = status === "ready" || status === "in_review";
  if (isOpen && (network === null || isChanging))
    return (
      <Question
        claim={claim}
        about={hospital}
        onCancel={isChanging ? () => setChanging(false) : undefined}
      />
    );
  return (
    <Section {...HEAD}>
      <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2">
        <div>
          <p>
            {network === null
              ? `Nobody has said whether ${hospital} is in the network.`
              : `${hospital} is ${network ? "in" : "outside"} the network.`}
          </p>
          {network !== null && (
            <p className="text-muted-foreground">{SAID_BY[network_from ?? "sender"]}</p>
          )}
        </div>
        {isOpen && (
          <Button variant="outline" onClick={() => setChanging(true)}>
            Change
          </Button>
        )}
      </div>
    </Section>
  );
}

interface QuestionProps {
  claim: DraftedClaim;
  about: string;
  onCancel?: () => void; // when there is an answer to go back to
}

function Question({ claim, about, onCancel }: QuestionProps) {
  const answer = useNetworkAnswer(claim.id);
  return (
    <Section {...HEAD}>
      <div className="appear">
        <p className="font-semibold">Is {about} in Starr Health&apos;s network?</p>
        <p className="text-muted-foreground">
          The co-pay depends on it. The answer is kept for the hospital&apos;s other claims.
        </p>
      </div>
      {answer.isError && <Notice tone="problem">{answer.error.message}</Notice>}
      <div className="flex appear flex-wrap gap-2">
        <Button variant="outline" disabled={answer.isPending} onClick={() => answer.mutate(true)}>
          Yes, in the network
        </Button>
        <Button variant="outline" disabled={answer.isPending} onClick={() => answer.mutate(false)}>
          No, outside it
        </Button>
        {onCancel && (
          <Button variant="ghost" disabled={answer.isPending} onClick={onCancel}>
            Cancel
          </Button>
        )}
      </div>
    </Section>
  );
}
