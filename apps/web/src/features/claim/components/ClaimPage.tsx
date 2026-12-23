import { useParams } from "react-router";
import { Loading } from "@/components/ui/Loading";
import { Notice } from "@/components/ui/Notice";
import { useClaim, useOpened } from "../api/claim";
import { isDrafted } from "../types";
import { ClaimDesk } from "./ClaimDesk";
import { Processing } from "./Processing";

export function ClaimPage() {
  const { claimId = "" } = useParams();
  const { data: claim, error } = useClaim(claimId);
  useOpened(claim);
  if (!claim) {
    return error ? (
      <div className="p-6">
        <Notice tone="problem">{error.message}</Notice>
      </div>
    ) : (
      <Loading what="the claim" />
    );
  }
  return (
    <>
      <title>{`${claim.external_id}, Starr Health claims`}</title>
      {isDrafted(claim) ? <ClaimDesk key={claim.id} claim={claim} /> : <Processing claim={claim} />}
    </>
  );
}
