import { UserRoundIcon } from "lucide-react";
import { ClaimType } from "@/components/ClaimType";
import { IconText } from "@/components/IconText";
import { useSession } from "@/features/session/api/session";
import { duration, moment, rupees, secondsSince } from "@/lib/format";
import { DECISIONS } from "@/lib/words";
import type { DraftedClaim } from "../types";
import { DeleteClaim } from "./DeleteClaim";

export function ClaimHeader({ claim }: { claim: DraftedClaim }) {
  const me = useSession().data;
  const value = (name: string) => claim.fields.find((field) => field.name === name)?.value;
  const member = claim.adjudication?.member;
  const cover = member?.sum_insured ?? value("sum_insured");
  const facts = [
    value("plan"),
    cover && `${rupees(cover)} sum insured`,
    member?.age_at_admission && `${member.age_at_admission} years old at admission`,
  ];
  const elsewhere = claim.status === "in_review" && claim.reviewer !== me?.name;
  return (
    <header className="grid gap-1">
      <div className="flex flex-wrap items-center justify-between gap-x-6">
        <h1 className="text-2xl font-semibold">
          {claim.external_id} <span className="font-normal">{value("patient_name")}</span>
        </h1>
        <div className="flex items-center gap-1.5 text-muted-foreground">
          {claim.decision
            ? `${DECISIONS[claim.decision.decision]}, ${moment(claim.decision.decided_at)}`
            : `Waiting ${duration(secondsSince(claim.received_at))}`}
          <DeleteClaim claim={claim} />
        </div>
      </div>
      <p className="flex flex-wrap gap-x-4">
        {claim.claim_type && <ClaimType type={claim.claim_type} />}
        <span className="text-muted-foreground">{facts.filter(Boolean).join(", ")}</span>
      </p>
      {elsewhere && claim.review_started_at && (
        <p>
          <IconText icon={UserRoundIcon} colour="text-blue">
            {claim.reviewer} opened this claim {duration(secondsSince(claim.review_started_at))} ago
            and has not decided it yet.
          </IconText>
        </p>
      )}
    </header>
  );
}
