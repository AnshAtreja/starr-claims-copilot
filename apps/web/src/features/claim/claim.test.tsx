import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { openApp } from "@/test/app";
import { ADJUDICATION, ASHA, CLAIM, DRAFT, decided, FIELD, NO_CHAT } from "@/test/data";
import { done, pretendServer, refuse } from "@/test/server";
import type { Claim, Page } from "./types";

const PATH = `/api/claims/${CLAIM.id}`;

function open(claim: Claim) {
  const server = pretendServer({
    "GET /api/session": ASHA,
    [`GET ${PATH}`]: claim,
    [`GET ${PATH}/audit`]: [],
    [`GET ${PATH}/questions`]: NO_CHAT,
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

test("a value to compare with the page says so, and one that was not found too", async () => {
  const age = { ...FIELD, name: "age", value: null, source: null, reason: "not on any page" };
  open({ ...CLAIM, fields: [{ ...FIELD, needs_a_look: true }, age] });
  const papers = within(await screen.findByRole("region", { name: "What the papers say" }));
  expect(papers.getByText("Compare with the page")).toBeVisible();
  expect(papers.getByText("Not found")).toBeVisible();
});

test("a page in Hindi can be read in English, and each line leads to its place", async () => {
  const [bill, card] = CLAIM.pages as [Page, Page];
  const source = { page_id: bill.id, box: { x0: 106, y0: 846, x1: 894, y1: 874 } };
  const lines = [{ written: "दस्ताने 500", english: "Gloves 500", source }];
  const { user } = open({ ...CLAIM, pages: [{ ...bill, lines }, card] });
  await user.click(await screen.findByText("This page in English"));
  expect(screen.getByText("दस्ताने 500")).toHaveAttribute("lang", "hi");
  await user.click(screen.getByRole("button", { name: "Gloves 500" }));
  expect(screen.getByTestId("mark")).toHaveStyle({ left: "10%", top: "60%" });
  await user.click(screen.getByRole("button", { name: "ID card" }));
  expect(screen.queryByText("This page in English")).not.toBeInTheDocument();
});

test("a value and a bill line in Hindi show the words they were read from", async () => {
  const inHindi = { written: "कमरा किराया", needs_a_look: true };
  const lines = ADJUDICATION.lines.map((line) => ({ ...line, ...inHindi }));
  open({
    ...CLAIM,
    fields: [{ ...FIELD, written: "रवि कुमार" }],
    adjudication: { ...ADJUDICATION, lines },
  });
  const papers = within(await screen.findByRole("region", { name: "What the papers say" }));
  expect(papers.getByText("रवि कुमार")).toBeVisible();
  const bill = within(screen.getByRole("region", { name: "The bill, line by line" }));
  expect(bill.getByText("कमरा किराया")).toBeVisible();
  expect(bill.getByText("Compare with the page")).toBeVisible();
});

const UNANSWERED: Claim = {
  ...CLAIM,
  unanswered: true,
  pages: CLAIM.pages.map((page) => ({
    ...page,
    notes: ["read by text recognition alone, because the AI service did not answer"],
  })),
};

test("what is not sure about some pages stands next to the amount, once, with their names", async () => {
  open(UNANSWERED);
  const draft = within(await screen.findByRole("region", { name: "The copilot's draft" }));
  expect(
    draft.getByText(
      "Bill and ID card: read by text recognition alone, because the AI service did not answer",
    ),
  ).toBeVisible();
});

test("a claim that the AI service did not answer for can be read again until it is decided", async () => {
  const { server, user } = open(UNANSWERED);
  await user.click(await screen.findByRole("button", { name: "Read it again" }));
  const question = within(await screen.findByRole("alertdialog")); // the draft would go
  await user.click(question.getByRole("button", { name: "Read it again" }));
  expect(server.sent("POST").at(-1)?.path).toBe(`${PATH}/retry`);
  cleanup();
  open(decided(UNANSWERED, "60000.00"));
  await screen.findByText(/did not answer/);
  expect(screen.queryByRole("button", { name: "Read it again" })).not.toBeInTheDocument();
});

test("a page that does not load says so and can be asked for again", async () => {
  const { user } = open(CLAIM);
  fireEvent.error(await screen.findByRole("img"));
  expect(screen.getByRole("alert")).toHaveTextContent("This page could not be shown.");
  await user.click(screen.getByRole("button", { name: "Try again" }));
  expect(screen.getByRole("img")).toHaveAccessibleName("Bill, page 1 of bill.png");
});

test("the type of the claim stands at its top, and the reason for it is said once", async () => {
  const adjudication = {
    ...ADJUDICATION,
    findings: [
      { kind: "claim_type", rule_id: "CLAIM_TYPE", clause_id: null, text: "Inpatient claim" },
      { kind: "note", rule_id: "CLAIM_TYPE", clause_id: null, text: "a name was hard to read" },
    ],
  } satisfies Claim["adjudication"];
  const draft = { ...DRAFT, reasons: ["Inpatient claim", "Payable as per policy"] };
  open({ ...CLAIM, claim_type: "daycare", draft, adjudication });
  expect(await screen.findByText("Day care")).toBeVisible();
  const summary = within(screen.getByRole("region", { name: "The copilot's draft" }));
  expect(summary.getAllByText("Inpatient claim")).toHaveLength(1);
  expect(summary.getByText("A name was hard to read")).toBeVisible();
});

/** A claim whose co-pay depends on the hospital, which is not on record. */
function openWithNetwork(network: boolean | null, changed: Partial<Claim> = {}) {
  const hospital = { ...FIELD, name: "hospital", value: "City Care Hospital" };
  const found = { rule_id: "NON_NETWORK_CO_PAY", clause_id: "CR-001.2", text: "not known" };
  const adjudication = { ...ADJUDICATION, findings: [{ ...found, kind: "officer" as const }] };
  const app = open({ ...CLAIM, network, fields: [hospital], adjudication, ...changed });
  app.server.routes[`PUT ${PATH}/network`] = done;
  return app;
}

function isAboveTheDraft(section: HTMLElement) {
  const draft = screen.getByRole("region", { name: "The copilot's draft" });
  return Boolean(section.compareDocumentPosition(draft) & Node.DOCUMENT_POSITION_FOLLOWING);
}

test("a hospital nobody has spoken about is a question, and the answer goes to the server", async () => {
  const { server, user } = openWithNetwork(null);
  const section = await screen.findByRole("region", { name: "Hospital network" });
  const card = within(section);
  expect(card.getByText("Is City Care Hospital in Starr Health's network?")).toBeVisible();
  expect(isAboveTheDraft(section)).toBe(true); // the amount rests on the answer
  expect(card.queryByRole("button", { name: "Cancel" })).not.toBeInTheDocument();
  await user.click(card.getByRole("button", { name: "No, outside it" }));
  expect(server.sent("PUT")).toMatchObject([{ path: `${PATH}/network`, body: { network: false } }]);
});

test("an answer that cannot be taken says why", async () => {
  const { server, user } = openWithNetwork(null);
  server.routes[`PUT ${PATH}/network`] = refuse(409, "Somebody has decided this claim");
  await user.click(await screen.findByRole("button", { name: "Yes, in the network" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Somebody has decided this claim");
});

test("what is known about the hospital says who said it, and can be corrected", async () => {
  const { server, user } = openWithNetwork(false, { network_from: "hospital" });
  const section = await screen.findByRole("region", { name: "Hospital network" });
  const card = within(section);
  expect(card.getByText("City Care Hospital is outside the network.")).toBeVisible();
  expect(card.getByText("Officers have said so about this hospital.")).toBeVisible();
  expect(isAboveTheDraft(section)).toBe(false);
  await user.click(card.getByRole("button", { name: "Change" }));
  await user.click(screen.getByRole("button", { name: "Cancel" }));
  await user.click(screen.getByRole("button", { name: "Change" }));
  await user.click(screen.getByRole("button", { name: "Yes, in the network" }));
  expect(server.sent("PUT")).toMatchObject([{ body: { network: true } }]);
});

test("once the claim is decided, its hospital's network can only be read", async () => {
  const { status, decision } = decided(CLAIM, "60000.00");
  openWithNetwork(true, { status, decision });
  const card = within(await screen.findByRole("region", { name: "Hospital network" }));
  expect(card.getByText("City Care Hospital is in the network.")).toBeVisible();
  expect(card.queryByRole("button", { name: "Change" })).not.toBeInTheDocument();
});

test.each([
  ["the rules do not look at it", {}],
  ["nothing is payable", { draft: { ...DRAFT, decision: "reject" as const } }],
])("nobody is asked about the network when %s", async (_, changed) => {
  const rules = "draft" in changed ? {} : { adjudication: CLAIM.adjudication };
  openWithNetwork(null, { ...changed, ...rules });
  expect(await screen.findByRole("region", { name: "The copilot's draft" })).toBeVisible();
  expect(screen.queryByRole("region", { name: "Hospital network" })).not.toBeInTheDocument();
});

test("opening a claim is told to the server once", async () => {
  const { server, user } = open(CLAIM);
  await user.click(await screen.findByRole("button", { name: "ID card" }));
  expect(server.sent("POST").map((call) => call.path)).toEqual([`${PATH}/open`]);
});

const FAILED: Claim = { ...CLAIM, status: "failed", draft: null, adjudication: null };

test("a claim that failed for no fault of its files can be read again", async () => {
  const { server, user } = open(FAILED);
  expect(await screen.findByRole("alert")).toHaveTextContent("Something went wrong while");
  expect(screen.queryByRole("link", { name: "Upload it again" })).not.toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Read it again" }));
  expect(server.sent("POST").map((call) => call.path)).toEqual([`${PATH}/retry`]);
});

test("a claim with a file that cannot be read says which, and leads to its upload", async () => {
  const { user } = open({ ...FAILED, bad_file: { name: "bill.pdf", problem: "locked" } });
  const problem = await screen.findByRole("alert");
  expect(problem).toHaveTextContent("bill.pdf is locked with a password.");
  expect(problem).toHaveTextContent("Ask for a copy without a password");
  expect(screen.queryByRole("button", { name: "Read it again" })).not.toBeInTheDocument();
  await user.click(screen.getByRole("link", { name: "Upload it again" }));
  expect(screen.getByLabelText("Claim id")).toHaveValue(CLAIM.external_id);
  expect(screen.getByLabelText("Policy number")).toHaveValue(CLAIM.policy_number);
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
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "This claim could not be loaded. Not your claim",
  );
});

test("a claim is deleted with a reason, and can be restored where it stands", async () => {
  const { server, user } = open(CLAIM);
  await user.click(await screen.findByRole("button", { name: "Delete this claim" }));
  const question = within(await screen.findByRole("alertdialog", { name: "Delete CLM-T1?" }));
  const reason = question.getByLabelText("Why is it deleted?");
  await user.click(question.getByRole("button", { name: "Delete the claim" }));
  expect(server.sent("POST").some(({ path }) => path.endsWith("/delete"))).toBe(false); // no reason
  await user.type(reason, "Uploaded twice");
  server.routes[`POST ${PATH}/delete`] = refuse(409, "A claim that was decided cannot be deleted");
  await user.click(question.getByRole("button", { name: "Delete the claim" }));
  await waitFor(() => expect(reason).toHaveAccessibleDescription(/that was decided cannot/));

  server.routes[`POST ${PATH}/delete`] = () => {
    server.routes[`GET ${PATH}`] = { ...CLAIM, status: "deleted" };
    return done;
  };
  await user.click(question.getByRole("button", { name: "Delete the claim" }));
  expect(await screen.findByText("This claim is deleted")).toBeVisible();
  expect(server.sent("POST").at(-1)?.body).toEqual({ reason: "Uploaded twice" });
  await waitFor(() => expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument());
  expect(screen.queryByRole("region", { name: "Decision" })).not.toBeInTheDocument();

  server.routes[`POST ${PATH}/restore`] = () => {
    server.routes[`GET ${PATH}`] = CLAIM;
    return done;
  };
  await user.click(screen.getByRole("button", { name: "Restore it" }));
  expect(await screen.findByRole("region", { name: "Decision" })).toBeVisible();
});

test("a decided claim cannot be deleted", async () => {
  open(decided(CLAIM, "60000.00"));
  await screen.findByRole("region", { name: "Decision" });
  expect(screen.queryByRole("button", { name: "Delete this claim" })).not.toBeInTheDocument();
});
