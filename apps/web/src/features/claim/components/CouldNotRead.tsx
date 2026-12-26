import { Link } from "react-router";
import { buttonVariants } from "@/components/ui/button";
import { Notice } from "@/components/Notice";
import { useQueueLeft } from "@/features/queue/hooks/useQueueLeft";
import type { Prefilled } from "@/features/upload/prefilled";
import { FILE_PROBLEMS } from "../fileProblems";
import type { Claim } from "../types";
import { ReadAgain } from "./ReadAgain";

/** Why there is no draft, and the way on: another copy of a file, or another try. */
export function CouldNotRead({ claim }: { claim: Claim }) {
  const { bad_file, external_id, policy_number } = claim;
  const { state } = useQueueLeft();
  const problem = bad_file && FILE_PROBLEMS[bad_file.problem];
  const prefilled: Prefilled = { claimId: external_id, policyNumber: policy_number };
  return (
    <>
      <Notice tone="problem">
        <p className="font-medium wrap-anywhere">
          {bad_file && problem
            ? `This claim could not be read: ${bad_file.name} ${problem.what}.`
            : "Something went wrong while this claim was being read."}
        </p>
        <p className="mt-1">
          {problem?.todo ?? "Try again. If that does not help, tell IT support the claim's id."}
        </p>
      </Notice>
      <div className="flex flex-wrap gap-2">
        {(!problem || problem.mayPass) && <ReadAgain claimId={claim.id} />}
        {problem && (
          <Link
            to="/claims/new"
            state={{ ...state, ...prefilled }}
            className={buttonVariants({ variant: problem.mayPass ? "outline" : "default" })}
          >
            Upload it again
          </Link>
        )}
      </div>
    </>
  );
}
