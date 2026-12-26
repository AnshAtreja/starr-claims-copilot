import { expect, test } from "vitest";
import { describe } from "./auditWords";
import type { AuditEntry } from "./types";

const entry = (event_type: string, payload: AuditEntry["payload"] = {}): AuditEntry => ({
  id: 1,
  actor: "Asha",
  at: "2026-12-22T10:00:00Z",
  hash: "",
  intact: true,
  event_type,
  payload,
});
const what = (event_type: string, payload?: AuditEntry["payload"]) =>
  describe(entry(event_type, payload)).what;

test("a flag is named once, however many signals raised it", () => {
  const signals = [{ code: "name_age_mismatch" }, { code: "name_age_mismatch" }];
  expect(what("fraud_signals", { signals })).toBe("Raised a flag: Name or age differs");
});

test("a claim that failed says what was wrong with a file, and never how a program put it", () => {
  const error = "DocumentError: unreadable PDF: Failed to load document (PDFium)";
  const failed = (problem: string | null) => what("processing_failed", { error, problem });
  expect(failed("locked")).toBe("Could not read it: a file is locked with a password");
  expect(failed(null)).toBe("Could not read it");
});

test("a deleted claim says why, in the words of who deleted it", () => {
  const deleted = entry("claim_deleted", { reason: "Uploaded twice", status: "ready" });
  expect(describe(deleted)).toEqual({
    what: "Deleted the claim",
    more: [],
    quote: "Uploaded twice",
  });
});

test("a draft names the rules that its amount was worked out by", () => {
  const drafted = { decision: "partial", payable_amount: 60000 };
  const { what, more } = describe(
    entry("draft_decision", { ...drafted, ruleset_version: "smart-2026.1" }),
  );
  expect([what, more]).toEqual(["Draft: Partly approved, ₹60,000", ["Under ruleset smart-2026.1"]]);
  expect(describe(entry("draft_decision", drafted)).more).toEqual([]); // no rules fitted the claim
});

test("a decision says what it is, how it compares with the draft, and the officer's words", () => {
  const decided = entry("decided", {
    decision: "partial",
    payable: "60000",
    kind: "overridden",
    reason: "The room was 12,000 a day",
    checked_flags: ["total_mismatch"],
  });
  expect(describe(decided)).toEqual({
    what: "Decision: Partly approved, ₹60,000",
    more: ["Not as the copilot had drafted it", "Flags checked: Total does not match"],
    quote: "The room was 12,000 a day",
  });
  expect(what("decided", { decision: "reject", payable: "0", kind: "accepted" })).toBe(
    "Decision: Rejected",
  );
});

test("a kind of entry that is not written any more still has a name", () => {
  expect(what("claim_opened", { review_started: false })).toBe("Claim opened");
});
