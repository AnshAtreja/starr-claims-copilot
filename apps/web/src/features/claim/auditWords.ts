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
  decision === "reject"
    ? DECISIONS.reject
    : `${DECISIONS[decision as Decision]}, ${rupees(amount as string)}`;
const flagNames = (codes: unknown[]) =>
  [...new Set(codes)].map((code) => FLAGS[code as Flag]).join(", ");

const KINDS: Record<string, string> = {
  accepted: "As the copilot had drafted it",
  settled: "Settled the query that the copilot had raised",
  overridden: "Not as the copilot had drafted it",
};

const EVENTS: Record<string, Words> = {
  claim_received: ({ files }) => `Received with ${counted(files as number, "file")}`,
  fraud_signals: ({ signals }) => {
    const codes = list(signals).map((signal) => (signal as { code: string }).code);
    return codes.length ? `Raised a flag: ${flagNames(codes)}` : "Took back its flags";
  },
  draft_decision: ({ decision, payable_amount }) => `Draft: ${outcome(decision, payable_amount)}`,
  review_started: () => "Started the review",
  decided: ({ decision, payable }) => `Decision: ${outcome(decision, payable)}`,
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
  network_set: ({ network, on_claim }) => {
    const where = on_claim ? `, on claim ${text(on_claim)}` : "";
    return `Said that the hospital is ${network ? "in" : "outside"} the network${where}`;
  },
};

interface Told {
  what: string;
  more: string[]; // about it, in our words
  quote: string; // the person's own
}

/** An entry in plain words: what was done, what belongs to it, and what the person said. A kind that
 * is not written any more has its name. */
export function describe({ event_type, payload }: AuditEntry): Told {
  return {
    what: EVENTS[event_type]?.(payload) ?? fromCode(event_type),
    more: MORE[event_type]?.(payload) ?? [],
    quote: text(payload.reason),
  };
}

const MORE: Record<string, (payload: Payload) => string[]> = {
  draft_decision: ({ ruleset_version }) =>
    ruleset_version ? [`Under ruleset ${text(ruleset_version)}`] : [],
  decided: ({ kind, checked_flags }) => {
    const checked = list(checked_flags);
    const how = KINDS[text(kind)] ?? text(kind);
    return checked.length ? [how, `Flags checked: ${flagNames(checked)}`] : [how];
  },
};

export function actorName(actor: string): string {
  return actor.startsWith("system:") ? "Copilot" : actor;
}
