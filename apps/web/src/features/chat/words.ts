import type { DraftedClaim } from "@/features/claim/types";
import type { Decision } from "@/lib/words";
import type { Answer } from "./types";

const ABOUT_THE_DRAFT: Record<Decision, string> = {
  approve: "Why does the draft approve the claim?",
  partial: "Why does the draft not pay in full?",
  reject: "Why does the draft reject the claim?",
  query: "What has to be settled first?",
};

/** What can be asked about this claim, for somebody who has not asked before. */
export function examples({ draft, pages }: DraftedClaim): string[] {
  const questions = [ABOUT_THE_DRAFT[draft.decision], "What was the patient treated for?"];
  if (pages.some((page) => page.doc_type === "prescription"))
    questions.push("Which medicines were prescribed?");
  return questions;
}

/** What an answer lacks. These sentences are ours: a model's are shown only with their proof. */
export function whatIsMissing({ verdict, left_out }: Answer): string | null {
  switch (verdict) {
    case "answered":
      return null;
    case "partly":
      return left_out ? leftOut(left_out) : "The rest was not found in the claim.";
    case "not_found":
      return "The copilot did not find this in the papers, the policy or the working.";
    case "declined": {
      const ours = "The copilot only says what is in this claim. It does not decide or advise.";
      return left_out ? `${ours} ${leftOut(left_out)}` : ours;
    }
    case "not_proven":
      return "The copilot could not prove its answer from the claim, so it is not shown.";
  }
}

function leftOut(count: number): string {
  return count === 1
    ? "One statement was left out, because the copilot could not prove it."
    : `${count} statements were left out, because the copilot could not prove them.`;
}
