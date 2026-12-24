import { fromCode, rupees } from "@/lib/format";
import { DECISIONS, type Decision, type Flag, FLAGS } from "@/lib/words";
import type { AuditEntry } from "./types";

type Payload = AuditEntry["payload"];
type Words = (payload: Payload) => string;

const text = (value: unknown) => (typeof value === "string" ? value : "");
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

const EVENTS: Record<string, Words> = {
  claim_received: ({ files }) =>
    `Received with ${files === 1 ? "1 file" : `${files as number} files`}`,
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
  processing_failed: ({ error }) => `Could not read it: ${text(error)}`,
  retry_requested: () => "Asked to have it read again",
  network_set: ({ network, on_claim }) => {
    const where = on_claim ? `, on claim ${text(on_claim)}` : "";
    return `Said that the hospital is ${network ? "in" : "outside"} the network${where}`;
  },
};

/** An audit entry in plain words: what was done, and what was said about it. */
export function describe({ event_type, payload }: AuditEntry): { what: string; said: string[] } {
  const what = EVENTS[event_type]?.(payload) ?? fromCode(event_type);
  if (event_type !== "decided") return { what, said: [] };
  const checked = list(payload.checked_flags);
  const said = [text(payload.reason)];
  if (checked.length) said.push(`Checked: ${flagNames(checked)}`);
  return { what, said };
}

export function actorName(actor: string): string {
  return actor.startsWith("system:") ? "Copilot" : actor;
}
