import { fromCode, rupees } from "@/lib/format";
import { DECISIONS, type Decision, type Flag, FLAGS } from "@/lib/words";
import { FILE_PROBLEMS, isProblem } from "./fileProblems";
import type { AuditEntry } from "./types";

type Payload = AuditEntry["payload"];
type Words = (payload: Payload) => string;

const text = (value: unknown) => (typeof value === "string" ? value : "");
const counted = (count: number, thing: string) => `${count} ${thing}${count === 1 ? "" : "s"}`;
const list = (value: unknown) => (Array.isArray(value) ? value : []) as unknown[];
const outcome = (decision: unknown, amount: unknown) =>
  `${DECISIONS[decision as Decision]}, ${rupees(amount as string)}`;
const flagNames = (codes: unknown[]) =>
  [...new Set(codes)].map((code) => FLAGS[code as Flag]).join(", ");

const KINDS: Record<string, string> = {
  accepted: "as drafted",
  settled: "after settling the query",
  overridden: "against the draft",
};

const NO_STATEMENTS: Record<string, string> = {
  not_found: "Did not find the answer in the claim",
  declined: "Did not answer it: the copilot does not decide or advise",
  not_proven: "Could not prove its answer, so none was shown",
};

const EVENTS: Record<string, Words> = {
  claim_received: ({ files }) => `Received with ${counted(files as number, "file")}`,
  fraud_signals: ({ signals }) => {
    const codes = list(signals).map((signal) => (signal as { code: string }).code);
    return codes.length ? `Raised a flag: ${flagNames(codes)}` : "Took back its flags";
  },
  adjudicated: ({ payable, ruleset_version }) =>
    `Worked out ${rupees(payable as string)} under ruleset ${text(ruleset_version)}`,
  draft_decision: ({ decision, payable_amount }) => `Draft: ${outcome(decision, payable_amount)}`,
  claim_opened: ({ review_started }) => (review_started ? "Started the review" : "Looked at it"),
  decided: ({ decision, payable, kind }) =>
    `Decision: ${outcome(decision, payable)}, ${KINDS[text(kind)] ?? text(kind)}`,
  core_confirmed: ({ reference }) => `The core system has the decision (${text(reference)})`,
  core_push_failed: () => "The core system did not take the decision",
  core_drift: () => "The core system had something else, so the decision was sent again",
  processing_failed: ({ problem }) =>
    isProblem(problem)
      ? `Could not read it: a file ${FILE_PROBLEMS[problem].what}`
      : "Could not read it",
  claim_deleted: () => "Deleted the claim",
  claim_restored: () => "Restored the claim",
  retry_requested: () => "Asked to have it read again",
  question_asked: () => "Asked a question about the claim",
  question_answered: ({ verdict, shown, left_out }) => {
    if (!shown) return NO_STATEMENTS[text(verdict)] ?? "Had no answer to it";
    const left = left_out ? `, and left out ${left_out as number} that it could not prove` : "";
    return `Answered it with ${counted(shown as number, "statement")}${left}`;
  },
  question_unanswered: () => "Could not answer it: the AI service did not answer",
  network_set: ({ network, on_claim }) => {
    const where = on_claim ? `, on claim ${text(on_claim)}` : "";
    return `Said that the hospital is ${network ? "in" : "outside"} the network${where}`;
  },
};

/** An audit entry in plain words: what was done, and what was said about it. */
export function describe({ event_type, payload }: AuditEntry): { what: string; said: string[] } {
  const what = EVENTS[event_type]?.(payload) ?? fromCode(event_type);
  if (event_type === "claim_deleted") return { what, said: [text(payload.reason)] };
  if (event_type !== "decided") return { what, said: [] };
  const checked = list(payload.checked_flags);
  const said = [text(payload.reason)];
  if (checked.length) said.push(`Checked: ${flagNames(checked)}`);
  return { what, said };
}

export function actorName(actor: string): string {
  return actor.startsWith("system:") ? "Copilot" : actor;
}
