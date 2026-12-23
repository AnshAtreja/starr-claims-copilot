import { screen, waitFor } from "@testing-library/react";
import { expect, test } from "vitest";
import { openApp } from "@/test/app";
import { ASHA } from "@/test/data";
import { pretendServer } from "@/test/server";
import type { Metrics } from "./api/metrics";

const DAY_S = 86_400;
const NOTHING_YET: Metrics = {
  received: 0,
  drafted: 0,
  queries: 0,
  flagged: 0,
  waiting: 0,
  oldest: null,
  late: 0,
  decided: 0,
  decided_by_kind: {},
  turnaround_s: null,
  slowest_s: null,
  handling_s: null,
  processing_s: null,
  reasons: {},
  daily: [],
  days: 30,
  turnaround_target_days: 4,
  cost_per_claim_inr: null,
};
const BUSY: Metrics = {
  ...NOTHING_YET,
  drafted: 20,
  queries: 5,
  waiting: 9,
  late: 2,
  decided: 11,
  decided_by_kind: { accepted: 6, overridden: 2, settled: 3 },
  turnaround_s: 1.5 * DAY_S,
  slowest_s: 5 * DAY_S,
  reasons: { misread: 2 },
};

function open(metrics: Metrics, me = ASHA) {
  const server = pretendServer({ "GET /api/session": me, "GET /api/metrics": metrics });
  return { server, ...openApp("/metrics") };
}

test("the turnaround is held against the days allowed", async () => {
  const { server } = open(BUSY);
  expect(await screen.findByText("1 day 12 h")).toBeVisible();
  expect(screen.getByText(/Within the 4 days allowed/)).toHaveTextContent("within 5 days");
  expect(screen.getByText("2 for longer than the 4 days allowed")).toBeVisible();
  expect(server.calls.at(-1)?.query.get("days")).toBe("30");
});

test("a median over the days allowed says so", async () => {
  open({ ...BUSY, turnaround_s: 4.5 * DAY_S });
  expect(await screen.findByText(/Over the 4 days allowed/)).toBeVisible();
});

test("a settled query is no departure from the draft", async () => {
  open(BUSY);
  expect(await screen.findByText("Officers kept 6 of 8 drafted answers (75%).")).toBeVisible();
  expect(screen.getByText("A document was misread")).toBeVisible();
});

test("before the first decision nothing is made up", async () => {
  open(NOTHING_YET);
  expect(await screen.findByText("No claim has been decided in this time.")).toBeVisible();
  expect(screen.queryByText(/Officers kept/)).not.toBeInTheDocument();
  expect(screen.getAllByText("Not known yet")).toHaveLength(3);
});

test("another range is asked of the server", async () => {
  const { server, user } = open(BUSY);
  await user.selectOptions(await screen.findByLabelText("The last"), "7 days");
  await waitFor(() => expect(server.calls.at(-1)?.query.get("days")).toBe("7"));
});

test("a supervisor can have the whole audit trail checked", async () => {
  const { server, user } = open(BUSY, { ...ASHA, role: "supervisor", limit: null });
  const check = await screen.findByRole("button", { name: "Check the audit trail" });
  server.routes["GET /api/audit/check"] = { events: 412, first_broken: null };
  await user.click(check);
  expect(await screen.findByText("All 412 entries are as they were written.")).toBeVisible();
  server.routes["GET /api/audit/check"] = { events: 412, first_broken: 57 };
  await user.click(check);
  expect(await screen.findByText("Entry 57 was changed after it was written.")).toBeVisible();
});

test("an officer is not offered the check", async () => {
  open(BUSY);
  await screen.findByText("1 day 12 h");
  expect(screen.queryByRole("button", { name: /audit trail/ })).not.toBeInTheDocument();
});
