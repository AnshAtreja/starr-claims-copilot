import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { openApp } from "@/test/app";
import { ASHA } from "@/test/data";
import { pretendServer, refuse } from "@/test/server";
import type { Metrics } from "./api/metrics";
import { slotsOf } from "./period";

const DAY_S = 86_400;
const NO_PERIOD: Metrics["before"] = {
  decided: 0,
  mine: 0,
  in_time: 0,
  decided_by_kind: {},
  turnaround_s: null,
  cost_per_claim_inr: null,
};
const NOTHING_YET: Metrics = {
  ...NO_PERIOD,
  before: NO_PERIOD,
  waiting: 0,
  oldest: null,
  mine_today: 0,
  late: 0,
  due_soon: 0,
  failed: 0,
  undelivered: 0,
  undelivered_claims: [],
  received: 0,
  drafted: 0,
  queries: 0,
  flagged: 0,
  outcomes: [{ decision: null, claims: 0, billed: "0", payable: null }],
  flags: [],
  reasons: {},
  daily: [],
  days: 30,
  turnaround_target_days: 4,
};
const BUSY: Metrics = {
  ...NOTHING_YET,
  decided: 11,
  mine: 7,
  mine_today: 2,
  in_time: 9,
  decided_by_kind: { accepted: 6, overridden: 2, settled: 3 },
  turnaround_s: 1.5 * DAY_S,
  cost_per_claim_inr: "0.45",
  before: {
    decided: 10,
    mine: 4,
    in_time: 4,
    decided_by_kind: { accepted: 9, overridden: 1 },
    turnaround_s: 4.5 * DAY_S,
    cost_per_claim_inr: "0.61",
  },
  waiting: 9,
  drafted: 20,
  queries: 5,
  flagged: 4,
  outcomes: [
    { decision: "partial", claims: 9, billed: "900000", payable: "610000.00" },
    { decision: "query", claims: 2, billed: "45000", payable: null },
    { decision: null, claims: 11, billed: "945000", payable: "610000.00" },
  ],
  flags: [{ code: "duplicate_bill", claims: 4, rejected: 1, paid: 0, open: 3 }],
  reasons: { misread: 2 },
};

function open(metrics: Metrics, me = ASHA) {
  const server = pretendServer({ "GET /api/session": me, "GET /api/metrics": metrics });
  return { server, ...openApp("/metrics") };
}

const card = async (name: string) => within(await screen.findByRole("region", { name }));

test("the turnaround is held against the days allowed and the period before", async () => {
  const { server } = open(BUSY);
  const turnaround = await card("Turnaround");
  expect(turnaround.getByText("1 day 12 h")).toBeVisible();
  expect(turnaround.getByText("9 of 11 decided within the 4 days allowed")).toBeVisible();
  expect(turnaround.getByText("Faster than in the 30 days before (4 days 12 h)")).toBeVisible();
  expect(server.calls.at(-1)?.query.get("days")).toBe("30");
});

test("a number says whether it went up or down, and nothing where there is no other", async () => {
  open({ ...BUSY, before: { ...BUSY.before, turnaround_s: BUSY.turnaround_s } });
  await card("Turnaround");
  const fact = (name: string) => screen.getByText(name).closest("div");
  expect(fact("Claims you decided")).toHaveTextContent("7of 11 by everybody, 2 of yours today");
  expect(fact("Claims you decided")).not.toHaveTextContent("before");
  expect(screen.getByText("The same as in the 30 days before")).toBeVisible();
  expect(fact("Drafts kept")).toHaveTextContent(
    "75%6 of 8 drafted answersFewer than in the 30 days before (90%)",
  );
  expect(fact("Cost of the AI per claim")).toHaveTextContent("Less than in the 30 days before");
});

test("what needs somebody leads to its claims", async () => {
  const named = [
    { id: "a", external_id: "CLM-T1" },
    { id: "b", external_id: "CLM-T2" },
  ];
  open({ ...BUSY, late: 1, due_soon: 4, failed: 3, undelivered: 2, undelivered_claims: named });
  const now = await card("Right now");
  expect(now.getByText(/^1/).closest("li")).toHaveTextContent(
    "1 has waited longer than the 4 days allowed",
  );
  expect(now.getByRole("link", { name: "1 has waited longer" })).toHaveAttribute("href", "/");
  expect(now.getByRole("link", { name: "4 will be late" }).closest("li")).toHaveTextContent(
    "4 will be late within the next 24 hours",
  );
  expect(now.getByRole("link", { name: "3 could not be read" })).toHaveAttribute(
    "href",
    "/?view=processing",
  );
  expect(now.getByRole("link", { name: "CLM-T2" })).toHaveAttribute("href", "/claims/b");
  expect(now.getByText(/The core system/)).toHaveTextContent(
    "did not take the decision on CLM-T1 and CLM-T2. Tell IT support.",
  );
  expect(now.queryByText("Nothing is late or stuck.")).not.toBeInTheDocument();
});

test("many decisions that did not arrive are counted, not listed", async () => {
  const named = [{ id: "a", external_id: "CLM-T1" }];
  open({ ...BUSY, undelivered: 41, undelivered_claims: named });
  const now = await card("Right now");
  expect(now.getByText(/The core system/)).toHaveTextContent("on CLM-T1 and 40 more.");
});

test("what was decided is shown in claims and in rupees", async () => {
  open(BUSY);
  const decided = await card("What was decided");
  expect(decided.getByText("₹6,10,000").parentElement).toHaveTextContent(
    "₹6,10,000to pay, of ₹9,45,000 billed",
  );
  expect(decided.getByText("₹6,10,000 of ₹9,00,000")).toBeVisible();
  expect(decided.getByText("₹45,000 billed, open until it is settled")).toBeVisible();
  const flags = await card("Flags");
  expect(flags.getByText("4 of 20 drafts have a flag.")).toBeVisible();
  expect(flags.getByText("1 rejected, 3 open")).toBeVisible();
});

test("before the first decision nothing is made up", async () => {
  open(NOTHING_YET);
  const turnaround = await card("Turnaround");
  expect(turnaround.getByText("No claim has been decided in this time.")).toBeVisible();
  expect(screen.getByText("Nothing is late or stuck.")).toBeVisible();
  expect(screen.getAllByText("Not known yet")).toHaveLength(2);
  expect(screen.queryByText(/₹/)).not.toBeInTheDocument();
});

test("pointing at a day shows its numbers, and all of them are there as a table", async () => {
  const daily = [
    { day: "2026-12-23", received: 1200, decided: 3 },
    { day: "2026-12-24", received: 0, decided: 0 },
    { day: "2026-12-25", received: 7, decided: 11 },
  ];
  const { user } = open({ ...BUSY, daily });
  const chart = await card("Day by day");
  const says = () => chart.getByText(/received,/).textContent;
  expect(says()).toBe("In 3 days: 1,207 received, 14 decided");
  const [first] = chart.getAllByTestId("slot");
  if (!first) throw new Error("the chart has no slots");
  fireEvent.mouseEnter(first);
  expect(says()).toBe("Wed, 23 Dec: 1,200 received, 3 decided");
  await user.click(chart.getByText("As a table"));
  const days = chart.getAllByRole("rowheader").map((head) => head.textContent);
  expect(days).toEqual(["Fri, 25 Dec", "Wed, 23 Dec"]); // on the day between, nothing happened
});

test("a quarter of a year is shown in weeks that add up", async () => {
  const daily = Array.from({ length: 91 }, (_, index) => ({
    day: new Date(Date.UTC(2026, 8, 27 + index)).toISOString().slice(0, 10),
    received: 2,
    decided: 1,
  }));
  const weeks = slotsOf(daily);
  expect(weeks).toHaveLength(13);
  expect(weeks[0]).toEqual({ name: "Week from Sun, 27 Sept", received: 14, decided: 7 });
  open({ ...BUSY, days: 91, daily });
  const chart = await card("Week by week");
  expect(chart.getByText(/received,/)).toHaveTextContent("In 13 weeks: 182 received, 91 decided");
});

test("another range is asked of the server", async () => {
  const { server, user } = open(BUSY);
  await user.selectOptions(await screen.findByLabelText("The last"), "13 weeks");
  await waitFor(() => expect(server.calls.at(-1)?.query.get("days")).toBe("91"));
});

test("when they cannot be loaded, the page says so and tries again", async () => {
  const { server, user } = open(BUSY);
  server.routes["GET /api/metrics"] = refuse(422, { days: "Input should be less than 365" });
  const again = await screen.findByRole("button", { name: "Try again" });
  expect(screen.getByRole("alert")).toHaveTextContent("The metrics could not be loaded.");
  server.routes["GET /api/metrics"] = BUSY;
  await user.click(again);
  expect(await screen.findByText("1 day 12 h")).toBeVisible();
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
  await card("Turnaround");
  expect(screen.queryByRole("button", { name: /audit trail/ })).not.toBeInTheDocument();
});
