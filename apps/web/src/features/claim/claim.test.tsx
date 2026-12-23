import { screen, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { openApp } from "@/test/app";
import { ASHA, CLAIM } from "@/test/data";
import { done, pretendServer, refuse } from "@/test/server";
import type { Claim } from "./types";

const PATH = `/api/claims/${CLAIM.id}`;

function open(claim: Claim) {
  const server = pretendServer({
    "GET /api/session": ASHA,
    [`GET ${PATH}`]: claim,
    [`GET ${PATH}/audit`]: [],
    [`POST ${PATH}/open`]: done,
    [`POST ${PATH}/retry`]: done,
  });
  return { server, ...openApp(`/claims/${claim.id}`) };
}

test("a value leads to its place on the page it was read from", async () => {
  const { user } = open(CLAIM);
  await user.click(await screen.findByRole("button", { name: "Ravi Kumar" }));
  expect(screen.getByRole("img")).toHaveAccessibleName("ID card, page 1 of card.png");
  expect(screen.getByTestId("mark")).toHaveStyle({
    left: "20%", // the box starts at 206 of 1000, less the highlighter's margin of 6
    top: "10%",
    width: "20%",
  });
});

test("a line opens its working: each step, the amount after it, and the clause's words", async () => {
  const { user } = open(CLAIM);
  const line = await screen.findByRole("button", { name: "Room rent" });
  await user.click(line);
  expect(line).toHaveAttribute("aria-expanded", "true");
  expect(screen.getByRole("img")).toHaveAccessibleName("Bill, page 1 of bill.png");
  expect(screen.getByTestId("mark")).toHaveStyle({ left: "10%", top: "50%" });
  const bill = screen.getByRole("region", { name: "The bill, line by line" });
  expect(bill).toHaveTextContent("₹18,000 a day is above the limit of ₹10,000 a day");
  expect(bill).toHaveTextContent("Room rent is payable up to 1% of the sum insured per day.");
});

test("a place on the paper leads back to its value", async () => {
  const { user } = open(CLAIM);
  await user.click(await screen.findByTitle("Room rent"));
  expect(screen.getByRole("button", { name: "Room rent" })).toHaveClass("bg-mark");
  expect(screen.getByTestId("mark")).toBeInTheDocument();
});

test("a value that was hard to read says so, and one that was not found too", async () => {
  const [name] = CLAIM.fields;
  if (!name) throw new Error("the test claim has no fields");
  const age = { ...name, name: "age", value: null, source: null, reason: "not on any page" };
  open({ ...CLAIM, fields: [{ ...name, needs_a_look: true }, age] });
  const papers = within(await screen.findByRole("region", { name: "What the papers say" }));
  expect(papers.getByText("Hard to read, please check")).toBeVisible();
  expect(papers.getByText("Not found")).toBeVisible();
});

test("what is not sure about a page stands next to the amount, once", async () => {
  const notes = ["no model could read some pages, so their values are less sure"];
  open({ ...CLAIM, pages: CLAIM.pages.map((page) => ({ ...page, notes })) });
  const draft = within(await screen.findByRole("region", { name: "The copilot's draft" }));
  expect(draft.getByText(/^No model could read some pages/)).toBeVisible();
});

test("opening a claim is told to the server once", async () => {
  const { server, user } = open(CLAIM);
  await user.click(await screen.findByRole("button", { name: "ID card" }));
  expect(server.sent("POST").map((call) => call.path)).toEqual([`${PATH}/open`]);
});

test("a claim that could not be read can be read again", async () => {
  const { server, user } = open({
    ...CLAIM,
    status: "failed",
    error: "unreadable PDF",
    draft: null,
    adjudication: null,
  });
  await user.click(await screen.findByRole("button", { name: "Read it again" }));
  expect(server.sent("POST").map((call) => call.path)).toEqual([`${PATH}/retry`]);
});

test.each([
  ["a claim that does not exist", refuse(404, "There is no such claim")],
  ["an address that is not even an id", refuse(422, { claim_id: "Input should be a valid UUID" })],
])("%s says so, and leads back to the queue", async (_, answer) => {
  pretendServer({ "GET /api/session": ASHA, "GET /api/claims/CLM003": answer });
  openApp("/claims/CLM003");
  expect(await screen.findByRole("heading", { name: "There is no such claim" })).toBeVisible();
  expect(screen.getByRole("link", { name: "Go to the queue" })).toHaveAttribute("href", "/");
});

test("a claim that the server will not show says why", async () => {
  pretendServer({ "GET /api/session": ASHA, [`GET ${PATH}`]: refuse(403, "Not your claim") });
  openApp(`/claims/${CLAIM.id}`);
  expect(await screen.findByRole("alert")).toHaveTextContent("Not your claim");
});
