import { expect, test } from "vitest";
import { describe } from "./auditWords";
import type { AuditEntry } from "./types";

const entry = (event_type: string, payload: AuditEntry["payload"]): AuditEntry => ({
  id: 1,
  actor: "system:copilot",
  at: "2026-12-22T10:00:00Z",
  hash: "",
  intact: true,
  event_type,
  payload,
});

test("a flag is named once, however many signals raised it", () => {
  const signals = [{ code: "name_age_mismatch" }, { code: "name_age_mismatch" }];
  expect(describe(entry("fraud_signals", { signals })).what).toBe(
    "Raised a flag: Name or age differs",
  );
});

test.each([
  [{ verdict: "answered", shown: 2, left_out: 0 }, "Answered it with 2 statements"],
  [
    { verdict: "partly", shown: 1, left_out: 1 },
    "Answered it with 1 statement, and left out 1 that it could not prove",
  ],
  [
    { verdict: "not_proven", shown: 0, left_out: 1 },
    "Could not prove its answer, so none was shown",
  ],
])("an answer in the chat says what could be shown of it", (payload, words) => {
  expect(describe(entry("question_answered", payload)).what).toBe(words);
});
