import { screen, waitFor } from "@testing-library/react";
import { expect, onTestFinished, test, vi } from "vitest";
import type { Claim } from "@/features/claim/types";
import { openApp } from "@/test/app";
import {
  ADJUDICATION,
  ASHA,
  CLAIM,
  decided,
  DRAFT,
  NO_CHAT,
  queueOf,
  TOTAL_FLAG,
} from "@/test/data";
import { done, pretendServer, refuse } from "@/test/server";

const PATH = `/api/claims/${CLAIM.id}`;
const DECIDE = `POST ${PATH}/decisions`;
const TAKEN: Claim = {
  ...CLAIM,
  id: "c1a22222-2222-4222-8222-222222222222",
  external_id: "CLM-T2",
  status: "in_review", // a colleague has it open
};
const NEXT: Claim = {
  ...CLAIM,
  id: "c1a33333-3333-4333-8333-333333333333",
  external_id: "CLM-T3",
  status: "ready",
};

function open(claim: Claim) {
  const server = pretendServer({
    "GET /api/session": ASHA,
    "GET /api/claims": queueOf(claim, TAKEN, NEXT),
    [`GET ${PATH}`]: claim,
    [`GET ${PATH}/audit`]: [],
    [`GET ${PATH}/questions`]: NO_CHAT,
    [`POST ${PATH}/open`]: done,
  });
  const accept = (payable: string) => {
    server.routes[DECIDE] = () => {
      server.routes[`GET ${PATH}`] = decided(claim, payable);
      return Response.json({ id: "dec11111-1111-4111-8111-111111111111" }, { status: 201 });
    };
  };
  const lastDecision = () => server.calls.findLast((c) => c.path.endsWith("/decisions"))?.body;
  return { server, accept, lastDecision, ...openApp(`/claims/${claim.id}`) };
}

test("one press pays what was drafted, and a claim nobody has opened is next", async () => {
  const { user, accept, lastDecision } = open(CLAIM);
  accept("60000.00");
  await user.click(await screen.findByRole("button", { name: "Pay ₹60,000" }));
  expect(await screen.findByText("On its way to the core system")).toBeVisible();
  expect(await screen.findByRole("link", { name: "Next claim: CLM-T3" })).toBeVisible();
  expect(lastDecision()).toEqual({
    action: "pay",
    amount: "60000",
    reason: "",
    reason_code: null,
    checked_flags: [],
    adjudication_id: ADJUDICATION.id,
    replaces: null,
  });
});

test("a refusal for an unchecked flag leads to its tick, which is then sent along", async () => {
  const { server, user, accept, lastDecision } = open({ ...CLAIM, flags: [TOTAL_FLAG] });
  server.routes[DECIDE] = refuse(422, { checked_flags: "Check every flag before deciding" });
  await user.click(await screen.findByRole("button", { name: "Pay ₹60,000" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Check every flag before deciding");
  const tick = screen.getByRole("checkbox", { name: "I have checked this" });
  expect(tick).toHaveFocus();
  expect(tick).toBeInvalid();

  await user.keyboard(" ");
  accept("60000.00");
  await user.click(screen.getByRole("button", { name: "Pay ₹60,000" }));
  await screen.findByText("On its way to the core system");
  expect(lastDecision()).toMatchObject({ checked_flags: ["total_mismatch"] });
});

test("what is missing is said beside its field, and what was typed stays", async () => {
  const { server, user } = open(CLAIM);
  await user.click(await screen.findByRole("button", { name: "Decide otherwise" }));
  const amount = screen.getByLabelText("Amount in rupees");
  await user.clear(amount);
  await user.type(amount, "1,20,000");
  server.routes[DECIDE] = refuse(422, {
    amount: "Paying more than INR 1,00,000 against the draft needs a supervisor",
    reason: "Say why",
  });
  await user.click(screen.getByRole("button", { name: "Pay ₹1,20,000" }));
  await waitFor(() => expect(amount).toHaveFocus());
  expect(amount).toHaveValue("1,20,000");
  expect(amount).toHaveAccessibleDescription(/Paying more than ₹1,00,000 against the draft/);
  expect(screen.getByLabelText("In your words")).toHaveAccessibleDescription(/Say why/);
  expect(screen.queryByRole("alert")).not.toBeInTheDocument(); // it is said where it belongs
});

test("a message about a control that is not on the screen is said all the same", async () => {
  const { server, user } = open(CLAIM);
  await user.click(await screen.findByRole("button", { name: "Decide otherwise" }));
  await user.click(screen.getByRole("radio", { name: "Reject" }));
  server.routes[DECIDE] = refuse(422, { amount: "This needs a supervisor", reason: "Say why" });
  await user.click(screen.getByRole("button", { name: "Reject the claim" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(/^This needs a supervisor$/);
  expect(screen.getByLabelText("In your words")).toHaveAccessibleDescription(/Say why/);
});

test("the officer's own amount goes out with the reason", async () => {
  const { user, accept, lastDecision } = open(CLAIM);
  await user.click(await screen.findByRole("button", { name: "Decide otherwise" }));
  await user.clear(screen.getByLabelText("Amount in rupees"));
  await user.type(screen.getByLabelText("Amount in rupees"), "₹ 72,000");
  await user.selectOptions(screen.getByLabelText("Why not as drafted"), "misread");
  await user.type(screen.getByLabelText("In your words"), "The room was 12,000 a day");
  accept("72000.00");
  await user.click(screen.getByRole("button", { name: "Pay ₹72,000" }));
  await screen.findByText("On its way to the core system");
  expect(lastDecision()).toMatchObject({
    amount: "72000",
    reason: "The room was 12,000 a day",
    reason_code: "misread",
  });
});

test("when somebody else has decided meanwhile, the officer sees that decision", async () => {
  const { server, user } = open(CLAIM);
  const pay = await screen.findByRole("button", { name: "Pay ₹60,000" });
  server.routes[DECIDE] = refuse(409, "Somebody has decided this claim in the meantime");
  server.routes[`GET ${PATH}`] = decided(CLAIM, "55000.00");
  await user.click(pay);
  expect(await screen.findByRole("alert")).toHaveTextContent("in the meantime");
  expect(await screen.findByText("₹55,000")).toBeVisible();
});

test("when the draft has changed meanwhile, the officer sees the new one and starts from it", async () => {
  const { server, user } = open(CLAIM);
  await user.click(await screen.findByRole("button", { name: "Decide otherwise" }));
  await user.type(screen.getByLabelText("In your words"), "As agreed by phone");
  server.routes[DECIDE] = refuse(409, "The draft has changed since you opened the claim");
  server.routes[`GET ${PATH}`] = {
    ...CLAIM,
    draft: { ...DRAFT, payable: "51000.00" },
    adjudication: { ...ADJUDICATION, id: "ad222222-2222-4222-8222-222222222222" },
  };
  await user.click(screen.getByRole("button", { name: "Pay ₹60,000" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("The draft has changed");
  expect(await screen.findByRole("button", { name: "Pay ₹51,000" })).toBeVisible();
  expect(screen.getByLabelText("Amount in rupees")).toHaveValue("51000");
  expect(screen.getByLabelText("In your words")).toHaveValue("As agreed by phone");
  // Colleagues still see who has the claim: the new draft counts as opened too.
  expect(server.sent("POST").map((call) => call.path.split("/").at(-1))).toEqual([
    "open",
    "decisions",
    "open",
  ]);
});

test("a decision can be changed, and names the one it replaces", async () => {
  const { user, accept, lastDecision } = open(decided(CLAIM, "60000.00"));
  await user.click(await screen.findByRole("button", { name: "Change the decision" }));
  await user.click(screen.getByRole("radio", { name: "Reject" }));
  accept("0.00");
  await user.click(screen.getByRole("button", { name: "Reject the claim" }));
  await screen.findByRole("button", { name: "Change the decision" });
  expect(lastDecision()).toMatchObject({
    action: "reject",
    amount: null,
    replaces: "dec11111-1111-4111-8111-111111111111",
  });
});

test("a form that ends below the window's edge is moved up, so that its buttons show", async () => {
  const { user } = open(CLAIM);
  const other = await screen.findByRole("button", { name: "Decide otherwise" });
  const scrollBy = vi.fn();
  vi.stubGlobal("scrollBy", scrollBy);
  const size = vi.spyOn(Element.prototype, "getBoundingClientRect");
  onTestFinished(() => size.mockRestore());
  size.mockReturnValue({ bottom: window.innerHeight + 240 } as DOMRect);
  await user.click(other);
  expect(screen.getByRole("button", { name: "Cancel" })).toBeVisible();
  expect(scrollBy).toHaveBeenCalledExactlyOnceWith(0, 240);
});
