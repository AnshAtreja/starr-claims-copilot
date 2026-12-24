import { screen, waitFor, within } from "@testing-library/react";
import { expect, test } from "vitest";
import type { Claim } from "@/features/claim/types";
import { openApp } from "@/test/app";
import { ASHA, CLAIM, DRAFT, NO_CHAT } from "@/test/data";
import { done, pretendServer, refuse } from "@/test/server";
import type { Answer, Chat, Question, Quote } from "./types";

const PATH = `/api/claims/${CLAIM.id}`;
const ASK = `POST ${PATH}/questions`;
const CARD = CLAIM.pages.find((page) => page.doc_type === "id_card")?.id ?? "";
const EMPTY: Chat = { open: true, left: 40, questions: [] };

const QUOTE: Quote = { words: "", compare: false, page: null, clause_id: null };
const ON_THE_CARD: Quote = {
  ...QUOTE,
  words: "Name: Ravi Kumar",
  page: { page_id: CARD, box: { x0: 206, y0: 146, x1: 394, y1: 174 } },
};
const IN_THE_CLAUSE: Quote = { ...QUOTE, words: "up to 1% of the sum insured", clause_id: "4.1" };
const IN_THE_WORKING: Quote = { ...QUOTE, words: "INR 5,000 x 6 days" };

const ANSWER: Answer = {
  verdict: "answered",
  statements: [],
  clauses: [],
  left_out: 0,
  look_at: [],
};
const say = (text: string, ...quotes: Quote[]): Answer["statements"][number] => ({ text, quotes });

const ASKED: Question = {
  id: "9e511111-1111-4111-8111-111111111111",
  asked_by: "Kiran Rao",
  asked_at: "2026-12-24T09:00:00Z",
  question: "Who is the patient?",
  waiting: false,
  answer: { ...ANSWER, statements: [say("The patient is Ravi Kumar.", ON_THE_CARD)] },
  outdated: false,
};

function open(chat: Chat, claim: Claim = CLAIM) {
  const server = pretendServer({
    "GET /api/session": ASHA,
    [`GET ${PATH}`]: claim,
    [`GET ${PATH}/audit`]: [],
    [`GET ${PATH}/questions`]: chat,
    [`POST ${PATH}/open`]: done,
    [ASK]: Response.json({ id: ASKED.id }, { status: 201 }),
  });
  const show = (questions: Question[]) => {
    server.routes[`GET ${PATH}/questions`] = { ...chat, questions };
  };
  return { server, show, ...openApp(`/claims/${claim.id}`) };
}

const section = async () =>
  within(await screen.findByRole("region", { name: "Ask about this claim" }));

test("an example is asked with one press, and its answer appears when it is there", async () => {
  const { server, show, user } = open(EMPTY);
  const waiting = { ...ASKED, question: "Why does the draft not pay in full?", waiting: true };
  const chat = await section();
  expect(chat.queryByRole("button", { name: /medicines/ })).not.toBeInTheDocument(); // no such page
  show([{ ...waiting, answer: null }]);
  await user.click(chat.getByRole("button", { name: waiting.question }));
  expect(await chat.findByText("Looking through the claim")).toBeVisible();
  expect(chat.getByRole("button", { name: "Ask" })).toBeDisabled(); // one question at a time
  expect(server.sent("POST").at(-1)).toMatchObject({ body: { question: waiting.question } });

  const history = () => server.calls.filter(({ path }) => path === `${PATH}/audit`).length;
  const before = history();
  const statements = [say("Room rent is capped.", IN_THE_CLAUSE, IN_THE_WORKING)];
  show([{ ...waiting, waiting: false, answer: { ...ANSWER, statements } }]);
  expect(await chat.findByText("Room rent is capped.", {}, { timeout: 3_000 })).toBeVisible();
  expect(chat.getByText("up to 1% of the sum insured").tagName).toBe("MARK"); // in the clause
  expect(chat.getByText("₹5,000 × 6 days")).toBeVisible();
  expect(chat.getByRole("button", { name: "Ask" })).toBeEnabled();
  await waitFor(() => expect(history()).toBeGreaterThan(before));
});

test("the words a statement rests on lead to their place on the page", async () => {
  const { user } = open({ ...EMPTY, questions: [ASKED] });
  await user.click(await screen.findByRole("button", { name: "Name: Ravi Kumar" }));
  expect(screen.getByRole("img")).toHaveAccessibleName("ID card, page 1 of card.png");
  expect(screen.getByTestId("mark")).toHaveStyle({ left: "20%", top: "10%" });
});

test("a sentence that proves two statements is printed once", async () => {
  const [room, days] = ["The room rent is capped.", "The room was used for 6 days."];
  const statements = [
    say(room, IN_THE_WORKING, ON_THE_CARD),
    say(days, IN_THE_WORKING, ON_THE_CARD),
  ];
  open({ ...EMPTY, questions: [{ ...ASKED, answer: { ...ANSWER, statements } }] });
  const chat = await section();
  expect(chat.getAllByText("₹5,000 × 6 days")).toHaveLength(1);
  expect(chat.getByText("How the draft was worked out, as quoted above")).toBeVisible();
  expect(chat.getAllByRole("button", { name: /Name: Ravi Kumar/ })).toHaveLength(2);
});

test("the clause behind a sentence of the working can be read", async () => {
  const statements = [say("The room rent is capped.", IN_THE_WORKING)];
  const answer = { ...ANSWER, statements, clauses: ["4.1"] };
  const { user } = open({ ...EMPTY, questions: [{ ...ASKED, answer }] });
  const chat = await section();
  const clause = chat.getByText("Room rent is payable up to 1% of the sum insured per day.");
  expect(clause).not.toBeVisible();
  await user.click(chat.getByText("Read clause 4.1"));
  expect(clause).toBeVisible();
});

test("words that OCR does not confirm are to be compared with the page", async () => {
  const hard = { ...ON_THE_CARD, compare: true };
  const answer = { ...ANSWER, statements: [say("The patient is Ravi Kumar.", hard)] };
  open({ ...EMPTY, questions: [{ ...ASKED, answer }] });
  expect(await screen.findByText(/A second reading did not confirm this/)).toBeVisible();
});

test.each<[string, Partial<Answer>]>([
  ["The rest was not found in the claim.", { verdict: "partly" }],
  [
    "One statement was left out, because the copilot could not prove it.",
    { verdict: "partly", left_out: 1 },
  ],
  [
    "The copilot did not find this in the papers, the policy or the working.",
    { verdict: "not_found" },
  ],
  [
    "The copilot only says what is in this claim. It does not decide or advise.",
    { verdict: "declined" },
  ],
  [
    "The copilot could not prove its answer from the claim, so it is not shown.",
    { verdict: "not_proven", left_out: 2 },
  ],
])("what an answer lacks is said in our own words: %s", async (words, answer) => {
  open({ ...EMPTY, questions: [{ ...ASKED, answer: { ...ANSWER, ...answer } }] });
  expect(await screen.findByText(words)).toBeVisible();
});

test("the page an unproven statement was about can be looked at", async () => {
  const answer = { ...ANSWER, verdict: "not_proven" as const, left_out: 1, look_at: [CARD] };
  const { user } = open({ ...EMPTY, questions: [{ ...ASKED, answer }] });
  const chat = await section();
  await user.click(chat.getByRole("button", { name: "ID card" }));
  expect(screen.getByRole("img")).toHaveAccessibleName("ID card, page 1 of card.png");
});

test("a question that cannot be asked stays in its field, with the reason", async () => {
  const { server, user } = open(EMPTY);
  server.routes[ASK] = refuse(409, "The question before this one is still being answered.");
  const chat = await section();
  const field = chat.getByRole("textbox", { name: "Your question" });
  await user.type(field, "Who signed the bill?{Enter}");
  expect(await chat.findByRole("alert")).toHaveTextContent("is still being answered");
  expect(field).toHaveValue("Who signed the bill?");

  server.routes[ASK] = Response.json({ id: ASKED.id }, { status: 201 });
  await user.click(chat.getByRole("button", { name: "Ask" }));
  await waitFor(() => expect(field).toHaveValue(""));
  expect(chat.queryByRole("alert")).not.toBeInTheDocument();
});

test("where no answer came or the draft has changed since, the same can be asked again", async () => {
  const outdated = { ...ASKED, id: "9e522222-2222-4222-8222-222222222222", outdated: true };
  const { server, show, user } = open({ ...EMPTY, questions: [{ ...ASKED, answer: null }] });
  const chat = await section();
  expect(chat.getByText("The copilot could not answer this just now.")).toBeVisible();
  show([{ ...ASKED, answer: null }, outdated]);
  await user.click(chat.getByRole("button", { name: "Ask again" }));
  expect(server.sent("POST").at(-1)).toMatchObject({ body: { question: ASKED.question } });
  expect(await chat.findByText("The draft has been worked out again since.")).toBeVisible();
});

test("earlier questions fold away, whoever asked them", async () => {
  const second = { ...ASKED, id: "9e522222-2222-4222-8222-222222222222", question: "How old?" };
  const { user } = open({ ...EMPTY, questions: [ASKED, second] });
  const chat = await section();
  const [first, last] = chat.getAllByRole("group");
  expect(first).not.toHaveAttribute("open");
  expect(last).toHaveAttribute("open");
  await user.click(chat.getByText(ASKED.question));
  expect(first).toHaveAttribute("open");
  expect(first).toHaveTextContent("Kiran Rao, 24 Dec, 2:30 pm");
});

test("the last questions are counted down, and then there are none", async () => {
  open({ ...EMPTY, left: 0, questions: [{ ...ASKED, answer: null }] });
  const chat = await section();
  expect(chat.getByText(/You have no questions left for now/)).toBeVisible();
  expect(chat.getByRole("textbox", { name: "Your question" })).toBeDisabled();
  expect(chat.queryByRole("button", { name: "Ask again" })).not.toBeInTheDocument();
});

test("without a model nothing can be asked, but what was asked can be read", async () => {
  open({ ...NO_CHAT, questions: [ASKED] });
  const chat = await section();
  expect(chat.getByText("The patient is Ravi Kumar.")).toBeVisible();
  expect(chat.queryByRole("textbox")).not.toBeInTheDocument();
});

test("without a model and without questions the claim shows no chat", async () => {
  open(NO_CHAT);
  await screen.findByRole("region", { name: "History" });
  expect(screen.queryByRole("region", { name: "Ask about this claim" })).not.toBeInTheDocument();
});

test("the examples fit the claim", async () => {
  const pages = CLAIM.pages.map((page) => ({ ...page, doc_type: "prescription" as const }));
  open(EMPTY, { ...CLAIM, pages, draft: { ...DRAFT, decision: "query" } });
  const chat = await section();
  expect(chat.getByRole("button", { name: "What has to be settled first?" })).toBeVisible();
  expect(chat.getByRole("button", { name: "Which medicines were prescribed?" })).toBeVisible();
});
