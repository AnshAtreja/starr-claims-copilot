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
