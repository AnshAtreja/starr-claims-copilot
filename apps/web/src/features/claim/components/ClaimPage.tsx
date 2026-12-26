import { useParams } from "react-router";
import { CouldNotLoad } from "@/components/CouldNotLoad";
import { Loading } from "@/components/Loading";
import { NotFound } from "@/components/NotFound";
import { BackToQueue } from "@/features/queue/components/BackToQueue";
import { ApiError } from "@/lib/api";
import { useClaim, useOpened } from "../api/claim";
import { isDrafted } from "../types";
import { ClaimDesk } from "./ClaimDesk";
import { ClaimSkeleton } from "./ClaimSkeleton";
import { Processing } from "./Processing";

export function ClaimPage() {
  const { claimId = "" } = useParams();
  const { data: claim, error, isFetching, refetch } = useClaim(claimId);
  useOpened(claim);
  if (!claim) {
    if (isUnknown(error)) return <NotFound what="claim" />;
    return error ? (
      <div className="mx-auto grid max-w-xl justify-items-start gap-4 p-4 sm:p-6">
        <BackToQueue className="-ml-2.5" />
        <CouldNotLoad
          what="This claim"
          why={error.message}
          isTrying={isFetching}
          onRetry={refetch}
        />
      </div>
    ) : (
      <Loading what="the claim">
        <ClaimSkeleton />
      </Loading>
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
