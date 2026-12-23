import { useParams } from "react-router";
import { Loading } from "@/components/Loading";
import { NotFound } from "@/components/NotFound";
import { Notice } from "@/components/Notice";
import { ApiError } from "@/lib/api";
import { useClaim, useOpened } from "../api/claim";
import { isDrafted } from "../types";
import { ClaimDesk } from "./ClaimDesk";
import { Processing } from "./Processing";

export function ClaimPage() {
  const { claimId = "" } = useParams();
  const { data: claim, error } = useClaim(claimId);
  useOpened(claim);
  if (!claim) {
    if (isUnknown(error)) return <NotFound what="claim" />;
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

/** No claim has this id (404), or the address is not even an id (422). */
function isUnknown(error: Error | null) {
  return error instanceof ApiError && (error.status === 404 || error.status === 422);
}
