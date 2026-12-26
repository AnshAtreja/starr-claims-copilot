import { nameOf } from "@/features/claim/pages";
import type { DraftedClaim, Page } from "@/features/claim/types";
import { sentence } from "@/lib/format";
import type { Decision } from "@/lib/words";
import type { Answer, OpenPart, Step } from "./types";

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

/** The words of a sentence as it is shown, so that it can be written out one after the other. */
export function wordsOf(text: string): string[] {
  return sentence(text).split(" ");
}

/** What the copilot is doing, as far as its last step tells. */
export function doingNow(last: Step | undefined): string {
  switch (last?.kind) {
    case undefined:
    case "opened":
      return "Opening the claim";
    case "asked":
      return "Looking through the claim";
    case "next_model":
      return "Asking another model";
    case "found":
    case "left_out":
      return "Checking the next sentence";
  }
}

/** What the copilot has done. */
export function whatWasDone({ kind, pages, page_id, clause_id }: Step, papers: Page[]): string {
  switch (kind) {
    case "opened":
      return `Opened ${pages === 1 ? "1 page" : `${pages} pages`}, the policy and the draft's working`;
    case "asked":
      return "Gave them to the AI model with the question";
    case "next_model":
      return "The first model gave no answer, so another one was asked";
    case "found": {
      const paper = papers.find((page) => page.id === page_id);
      if (paper) return `Found in the papers: ${nameOf(paper, papers)}`;
      if (page_id) return "Found in the papers";
      return clause_id
        ? `Found in the policy: clause ${clause_id}`
        : "Found in the draft's working";
    }
    case "left_out":
      return "Left out a sentence that the claim does not prove";
  }
}

/** A part of the question that stays open, in the officer's own words. */
export function whatIsOpen({ words, why }: OpenPart): string {
  if (why === "not_found")
    return words
      ? `Not found in the claim: “${words}”.`
      : "A part of this was not found in the claim.";
  const ours = "The copilot does not decide or advise.";
  return words ? `Not answered: “${words}”. ${ours}` : `A part of this is not answered. ${ours}`;
}

/** What an answer lacks beside its open parts. These sentences are ours: a model's are shown only
 * with their proof. */
export function whatIsMissing({ verdict, left_out, leaves }: Answer): string | null {
  const isSaid =
    verdict === "declined" ? leaves.some(({ why }) => why === "declined") : leaves.length > 0;
  if (isSaid && verdict !== "not_proven") return left_out ? leftOut(left_out) : null;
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
