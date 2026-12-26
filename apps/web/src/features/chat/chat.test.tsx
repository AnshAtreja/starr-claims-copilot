import { act, screen, waitFor, within } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import type { Claim } from "@/features/claim/types";
import { openApp } from "@/test/app";
import { ASHA, CLAIM, DRAFT, NO_CHAT } from "@/test/data";
import { done, pretendServer, refuse } from "@/test/server";
import type { Answer, Chat, Question, Quote, Step } from "./types";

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
  leaves: [],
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
  steps: [],
  so_far: [],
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

const button = () => screen.findByRole("button", { name: /^Ask about this claim/ });

/** The claim with its chat opened. */
async function openChat(questions: Chat, claim?: Claim) {
  const { user, ...rest } = open(questions, claim);
  await user.click(await button());
  const chat = within(screen.getByRole("region", { name: "Ask about this claim" }));
  return { user, chat, ...rest };
}

test("the chat is always in reach, opens over the working and closes with Escape", async () => {
  const { user } = open({ ...EMPTY, questions: [ASKED] });
  expect(await button()).toHaveAccessibleName("Ask about this claim 1 asked so far");
  expect(screen.queryByRole("region", { name: "Ask about this claim" })).not.toBeInTheDocument();
  await user.click(await button());
  expect(await button()).toHaveAttribute("aria-expanded", "true");
  expect(screen.getByRole("region", { name: "Ask about this claim" })).toHaveFocus();
  await user.keyboard("{Escape}");
  expect(screen.queryByRole("region", { name: "Ask about this claim" })).not.toBeInTheDocument();
  expect(await button()).toHaveFocus();
});

test("what lies under the chat is shown when it is needed, and what was typed stays", async () => {
  const { user, chat } = await openChat(EMPTY);
  await user.type(chat.getByRole("textbox", { name: "Your question" }), "Is the room");
  await user.click(screen.getByTitle("Room rent")); // on the bill: leads to its line in the working
  expect(screen.queryByRole("region", { name: "Ask about this claim" })).not.toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Decide otherwise" }));
  await user.type(screen.getByLabelText("In your words"), "As agreed");
  await user.click(await button());
  expect(screen.queryByLabelText("In your words")).not.toBeInTheDocument();
  expect(screen.getByRole("textbox", { name: "Your question" })).toHaveValue("Is the room");
  await user.click(screen.getByRole("button", { name: "Decide otherwise" }));
  expect(screen.queryByRole("textbox", { name: "Your question" })).not.toBeInTheDocument();
  expect(screen.getByLabelText("In your words")).toHaveValue("As agreed");
});

test("an example is asked with one press, and its answer appears when it is there", async () => {
  const { server, show, user, chat } = await openChat(EMPTY);
  const waiting = { ...ASKED, question: "Why does the draft not pay in full?", waiting: true };
  expect(chat.queryByRole("button", { name: /medicines/ })).not.toBeInTheDocument(); // no such page
  show([{ ...waiting, answer: null }]);
  await user.click(chat.getByRole("button", { name: waiting.question }));
  expect(await chat.findByText("Opening the claim")).toBeVisible();
  expect(chat.getByRole("button", { name: "Ask" })).toBeDisabled(); // one question at a time
  expect(server.sent("POST").at(-1)).toMatchObject({ body: { question: waiting.question } });

  const history = () => server.calls.filter(({ path }) => path === `${PATH}/audit`).length;
  const before = history();
  const statements = [say("Room rent is capped.", IN_THE_CLAUSE, IN_THE_WORKING)];
  show([{ ...waiting, waiting: false, answer: { ...ANSWER, statements } }]);
  expect(await chat.findByText("Room rent is capped.", {}, { timeout: 3_000 })).toBeVisible();
  expect((await chat.findByText("up to 1% of the sum insured")).tagName).toBe("MARK"); // in the clause
  expect(chat.getByText("₹5,000 × 6 days")).toBeVisible();
  expect(chat.getByRole("button", { name: "Ask" })).toBeEnabled();
  await waitFor(() => expect(history()).toBeGreaterThan(before));
});

test("the words a statement rests on lead to their place on the page", async () => {
  const { user, chat } = await openChat({ ...EMPTY, questions: [ASKED] });
  await user.click(chat.getByRole("button", { name: "Name: Ravi Kumar" }));
  expect(screen.getByRole("img")).toHaveAccessibleName("ID card, page 1 of card.png");
  expect(screen.getByTestId("mark")).toHaveStyle({ left: "20%", top: "10%" });
});

test("a sentence that proves two statements is printed once", async () => {
  const [room, days] = ["The room rent is capped.", "The room was used for 6 days."];
  const statements = [
    say(room, IN_THE_WORKING, ON_THE_CARD),
    say(days, IN_THE_WORKING, ON_THE_CARD),
  ];
  const answer = { ...ANSWER, statements };
  const { chat } = await openChat({ ...EMPTY, questions: [{ ...ASKED, answer }] });
  expect(chat.getAllByText("₹5,000 × 6 days")).toHaveLength(1);
  expect(chat.getByText("How the draft was worked out, as quoted above")).toBeVisible();
  expect(chat.getAllByRole("button", { name: /Name: Ravi Kumar/ })).toHaveLength(2);
});

test("the clause behind a sentence of the working can be read", async () => {
  const statements = [say("The room rent is capped.", IN_THE_WORKING)];
  const answer = { ...ANSWER, statements, clauses: ["4.1"] };
  const { user, chat } = await openChat({ ...EMPTY, questions: [{ ...ASKED, answer }] });
  const clause = chat.getByText("Room rent is payable up to 1% of the sum insured per day.");
  expect(clause).not.toBeVisible();
  await user.click(chat.getByText("Read clause 4.1"));
  expect(clause).toBeVisible();
});

test("words that OCR does not confirm are to be compared with the page", async () => {
  const hard = { ...ON_THE_CARD, compare: true };
  const answer = { ...ANSWER, statements: [say("The patient is Ravi Kumar.", hard)] };
  const { chat } = await openChat({ ...EMPTY, questions: [{ ...ASKED, answer }] });
  expect(chat.getByText(/A second reading did not confirm this/)).toBeVisible();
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
  const given = { ...ANSWER, ...answer };
  const { chat } = await openChat({ ...EMPTY, questions: [{ ...ASKED, answer: given }] });
  expect(chat.getByText(words)).toBeVisible();
});

test.each<[string[], Partial<Answer>]>([
  [
    [
      "Not found in the claim: “the patient's blood group”.",
      "Not answered: “should I approve this claim”. The copilot does not decide or advise.",
    ],
    {
      verdict: "declined",
      leaves: [
        { words: "the patient's blood group", why: "not_found" },
        { words: "should I approve this claim", why: "declined" },
      ],
    },
  ],
  [
    // Which part was declined is not named, so the usual sentence says it.
    [
      "Not found in the claim: “the ward”.",
      "The copilot only says what is in this claim. It does not decide or advise.",
    ],
    { verdict: "declined", leaves: [{ words: "the ward", why: "not_found" }] },
  ],
  [
    [
      "A part of this was not found in the claim.",
      "One statement was left out, because the copilot could not prove it.",
    ],
    { verdict: "partly", left_out: 1, leaves: [{ words: "", why: "not_found" }] },
  ],
])("each part of a question that stays open is named: %s", async (words, answer) => {
  const given = { ...ANSWER, ...answer };
  const { chat } = await openChat({ ...EMPTY, questions: [{ ...ASKED, answer: given }] });
  for (const sentence of words) expect(chat.getByText(sentence)).toBeVisible();
  expect(chat.queryByText("The rest was not found in the claim.")).not.toBeInTheDocument();
});

test("the page an unproven statement was about can be looked at", async () => {
  const answer = { ...ANSWER, verdict: "not_proven" as const, left_out: 1, look_at: [CARD] };
  const { user, chat } = await openChat({ ...EMPTY, questions: [{ ...ASKED, answer }] });
  await user.click(chat.getByRole("button", { name: "ID card" }));
  expect(screen.getByRole("img")).toHaveAccessibleName("ID card, page 1 of card.png");
});

test("a question that cannot be asked stays in its field, with the reason", async () => {
  const { server, user, chat } = await openChat(EMPTY);
  server.routes[ASK] = refuse(409, "The question before this one is still being answered.");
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
  const unanswered = { ...ASKED, answer: null };
  const { server, show, user, chat } = await openChat({ ...EMPTY, questions: [unanswered] });
  expect(chat.getByText(/^The AI service did not answer. Your question is kept/)).toBeVisible();
  show([unanswered, outdated]);
  await user.click(chat.getByRole("button", { name: "Ask again" }));
  expect(server.sent("POST").at(-1)).toMatchObject({ body: { question: ASKED.question } });
  expect(await chat.findByText("The draft has been worked out again since.")).toBeVisible();
  expect(chat.getAllByRole("button", { name: "Ask again" })).toHaveLength(1); // only the latest
});

test("an answer that takes long says that nobody has to wait for it", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const { chat } = await openChat({
    ...EMPTY,
    questions: [{ ...ASKED, waiting: true, answer: null }],
  });
  expect(chat.getByText("Opening the claim")).toBeVisible();
  await act(() => vi.advanceTimersByTimeAsync(20_000));
  expect(chat.getByText(/^This takes longer than usual/)).toBeVisible();
  vi.useRealTimers();
});

const did = (kind: Step["kind"], where: Partial<Step> = {}): Step => ({
  kind,
  pages: null,
  page_id: null,
  clause_id: null,
  ...where,
});

test("the officer sees what the copilot does, and each sentence as soon as it is proven", async () => {
  const waiting = { ...ASKED, waiting: true, answer: null };
  const { show, chat } = await openChat({ ...EMPTY, questions: [waiting] });
  const opened = [did("opened", { pages: 2 }), did("asked")];
  show([{ ...waiting, steps: opened }]);
  expect(await chat.findByRole("button", { name: "Looking through the claim" })).toBeVisible();
  expect(chat.getByText("Opened 2 pages, the policy and the draft's working")).toBeVisible();

  const steps = [...opened, did("found", { page_id: CARD }), did("found", { clause_id: "4.1" })];
  const statements = [say("The patient is Ravi Kumar.", ON_THE_CARD)];
  show([{ ...waiting, steps, so_far: statements }]);
  expect(await chat.findByText(/^The patient/)).toBeVisible(); // word by word
  expect(chat.queryByRole("button", { name: "Name: Ravi Kumar" })).not.toBeInTheDocument();
  expect(await chat.findByRole("button", { name: "Name: Ravi Kumar" })).toBeVisible();
  expect(chat.getByText("The patient is Ravi Kumar.")).toBeVisible();
  expect(chat.getByText("Found in the papers: ID card")).toBeVisible();
  expect(chat.getByText("Found in the policy: clause 4.1")).toBeVisible();
  expect(chat.getByRole("button", { name: "Checking the next sentence" })).toBeVisible();

  statements.push(say("The room rent is capped.", IN_THE_CLAUSE));
  show([{ ...ASKED, steps, answer: { ...ANSWER, statements, verdict: "partly" } }]);
  expect(await chat.findByText("The room rent is capped.")).toBeVisible();
  expect(await chat.findByText("The rest was not found in the claim.")).toBeVisible();
  const done = chat.getByRole("button", { name: "What the copilot did" });
  expect(done).toHaveAttribute("aria-expanded", "false");
});

test("what another model had begun gives way to the next one's answer", async () => {
  const waiting = { ...ASKED, waiting: true, answer: null };
  const first = { ...waiting, steps: [did("asked")], so_far: [say("Ravi.", ON_THE_CARD)] };
  const { show, chat } = await openChat({ ...EMPTY, questions: [first] });
  expect(await chat.findByText("Ravi.")).toBeVisible();
  show([{ ...waiting, steps: [did("asked"), did("next_model")] }]);
  expect(await chat.findByRole("button", { name: "Asking another model" })).toBeVisible();
  expect(chat.queryByText("Ravi.")).not.toBeInTheDocument();
});

test("the conversation shows every question and answer, whoever asked, and what was done", async () => {
  const steps = [did("opened", { pages: 1 }), did("found"), did("left_out")];
  const second = { ...ASKED, id: "9e522222-2222-4222-8222-222222222222", question: "How old?" };
  const questions = [ASKED, { ...second, steps }];
  const { user, chat } = await openChat({ ...EMPTY, questions });
  expect(chat.getByText(ASKED.question)).toBeVisible();
  expect(chat.getByText("How old?")).toBeVisible();
  expect(chat.getAllByText("The patient is Ravi Kumar.")).toHaveLength(2); // there at once
  expect(chat.getAllByText(/^Kiran Rao/)[0]).toHaveTextContent("Kiran Rao, 24 Dec, 2:30 pm");
  await user.click(chat.getByRole("button", { name: "What the copilot did" })); // of the second
  expect(chat.getByText("Opened 1 page, the policy and the draft's working")).toBeVisible();
  expect(chat.getByText("Found in the draft's working")).toBeVisible();
  expect(chat.getByText("Left out a sentence that the claim does not prove")).toBeVisible();
});

test("the last questions are counted down, and then there are none", async () => {
  const questions = [{ ...ASKED, answer: null }];
  const { chat } = await openChat({ ...EMPTY, left: 0, questions });
  expect(chat.getByText(/You have no questions left for now/)).toBeVisible();
  expect(chat.getByRole("textbox", { name: "Your question" })).toBeDisabled();
  expect(chat.queryByRole("button", { name: "Ask again" })).not.toBeInTheDocument();
});

test("without a model nothing can be asked, but what was asked can be read", async () => {
  const { chat } = await openChat({ ...NO_CHAT, questions: [ASKED] });
  expect(chat.getByText("The patient is Ravi Kumar.")).toBeVisible();
  expect(chat.queryByRole("textbox")).not.toBeInTheDocument();
});

test("without a model and without questions the claim shows no chat", async () => {
  open(NO_CHAT);
  await screen.findByRole("region", { name: "History" });
  expect(screen.queryByRole("button", { name: /Ask about/ })).not.toBeInTheDocument();
});

test("the examples fit the claim", async () => {
  const pages = CLAIM.pages.map((page) => ({ ...page, doc_type: "prescription" as const }));
  const query: Claim = { ...CLAIM, pages, draft: { ...DRAFT, decision: "query" } };
  const { chat } = await openChat(EMPTY, query);
  expect(chat.getByRole("button", { name: "What has to be settled first?" })).toBeVisible();
  expect(chat.getByRole("button", { name: "Which medicines were prescribed?" })).toBeVisible();
});
