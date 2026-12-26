import { screen, waitFor, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { openApp } from "@/test/app";
import { ASHA, CLAIM, NO_CHAT } from "@/test/data";
import { type Call, done, pretendServer, refuse } from "@/test/server";
import type { AuditEntry } from "./types";

const PATH = `/api/claims/${CLAIM.id}`;

const entry = (id: number, event_type: string, changed: Partial<AuditEntry> = {}): AuditEntry => ({
  id,
  actor: "Asha Bhide",
  at: `2026-12-22T10:0${id}:00Z`,
  hash: "",
  intact: true,
  event_type,
  payload: {},
  ...changed,
});

async function open(route: object) {
  const server = pretendServer({
    "GET /api/session": ASHA,
    [`GET ${PATH}`]: CLAIM,
    [`GET ${PATH}/audit`]: route,
    [`GET ${PATH}/questions`]: NO_CHAT,
    [`POST ${PATH}/open`]: done,
  });
  const { user } = openApp(`/claims/${CLAIM.id}`);
  const tab = await screen.findByRole("tab", { name: "History" });
  const asked = () => server.calls.filter(({ path }) => path === `${PATH}/audit`);
  return { server, user, tab, asked };
}

/** The history of these entries, the latest first, opened. */
async function openHistory(...entries: AuditEntry[]) {
  const opened = await open({ entries, has_earlier: false });
  await opened.user.click(opened.tab);
  const history = within(screen.getByRole("tabpanel", { name: "History" }));
  await history.findByText(/^Sealed|^Changed after it was written:/);
  return { ...opened, history };
}

test("the history is asked for only when somebody opens it", async () => {
  const { user, tab, asked } = await open({ entries: [entry(1, "claim_restored")] });
  expect(await screen.findByRole("region", { name: "The copilot's draft" })).toBeVisible();
  expect(asked()).toHaveLength(0);
  await user.click(tab);
  expect(await screen.findByText("Restored the claim")).toBeVisible();
  expect(asked()).toHaveLength(1);
  expect(screen.queryByRole("region", { name: "The copilot's draft" })).not.toBeInTheDocument();
  await user.click(screen.getByRole("tab", { name: "Claim" }));
  expect(screen.getByRole("region", { name: "The copilot's draft" })).toBeVisible();
});

test("the latest stands first, under its day, with who did it and when", async () => {
  const received = entry(1, "claim_received", { actor: "system:intake", payload: { files: 2 } });
  const next = entry(2, "retry_requested", { at: "2026-12-23T04:00:00Z" });
  const { history } = await openHistory(next, received);
  expect(history.getAllByRole("listitem").map((item) => item.textContent)).toEqual([
    "Wed, 23 DecAsked to have it read again9:30 amAsha Bhide",
    "Tue, 22 DecReceived with 2 files3:31 pmCopilot",
  ]);
  expect(history.getByText("Sealed, and nothing here has been changed since")).toBeVisible();
});

test("an entry that was changed afterwards is marked, and the officer is told what to do", async () => {
  const { history } = await openHistory(
    entry(2, "claim_restored", { intact: false }),
    entry(1, "retry_requested"),
  );
  const [changed, untouched] = history.getAllByRole("listitem");
  expect(changed).toHaveTextContent("Changed after it was written");
  expect(untouched).not.toHaveTextContent("Changed after it was written");
  expect(history.getByText(/1 of these 2 entries/)).toHaveTextContent("Tell your supervisor");
});

test("a long history goes on where it stopped, also after an attempt that failed", async () => {
  let isBroken = true;
  const { user, tab, asked } = await open(({ query }: Call) => {
    if (!query.has("before"))
      return {
        entries: [entry(9, "retry_requested"), entry(8, "claim_restored")],
        has_earlier: true,
      };
    if (isBroken) return refuse(409, "Not now");
    return { entries: [entry(7, "claim_received", { payload: { files: 1 } })], has_earlier: false };
  });
  await user.click(tab);
  await user.click(await screen.findByRole("button", { name: "Show earlier" }));
  expect(await screen.findByText(/^What came before could not be loaded/)).toBeVisible();
  expect(screen.getByText("Restored the claim")).toBeVisible(); // what was there stays
  isBroken = false;
  await user.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByText("Received with 1 file")).toBeVisible();
  expect(asked().map(({ query }) => query.get("before"))).toEqual([null, "8", "8"]);
  expect(screen.queryByRole("button", { name: "Show earlier" })).not.toBeInTheDocument();
});

test("a press on the paper leads from the history to the value on the claim", async () => {
  const { user } = await openHistory(entry(1, "retry_requested"));
  const [place] = document.querySelectorAll("button[title]");
  if (!place) throw new Error("No value of the claim has a place on this page");
  await user.click(place);
  expect(screen.getByRole("tab", { name: "Claim" })).toHaveAttribute("aria-selected", "true");
  expect(screen.getByRole("region", { name: "The copilot's draft" })).toBeVisible();
});

test("a ? says what something is, and goes away again", async () => {
  const { user, history } = await openHistory(entry(1, "retry_requested"));
  await user.click(history.getByRole("button", { name: "What is this: What happened" }));
  const words = await screen.findByRole("dialog", { name: "What happened" });
  expect(words).toHaveTextContent("Nobody can edit or delete an entry.");
  await user.keyboard("{Escape}");
  await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
});
