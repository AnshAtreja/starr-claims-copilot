/** Made-up people and claims. They have the API's types, so a change of the API shows up here. */
import type { Schemas } from "@/lib/api";
import type { Claim } from "@/features/claim/types";

export const ASHA: Schemas["Me"] = {
  username: "asha",
  name: "Asha Bhide",
  role: "officer",
  limit: "100000",
};

const BILL = "0b111111-1111-4111-8111-111111111111";
const CARD = "0ca11111-1111-4111-8111-111111111111";

const page = {
  number: 1,
  width: 1000,
  height: 1400,
  copy_of: null,
  read_by: null,
  notes: [],
  lines: [],
};
const roomRent = { page_id: BILL, box: { x0: 106, y0: 706, x1: 894, y1: 734 } };
const cardName = { page_id: CARD, box: { x0: 206, y0: 146, x1: 394, y1: 174 } };

export const FIELD: Claim["fields"][number] = {
  name: "patient_name",
  value: "Ravi Kumar",
  written: null,
  confidence: 0.95,
  needs_a_look: false,
  reason: "from the ID card; bill agrees",
  source: cardName,
  candidates: [],
};

export const DRAFT: NonNullable<Claim["draft"]> = {
  decision: "partial",
  payable: "60000.00",
  reasons: ["Room rent capped (clause 4.1)"],
};

export const ADJUDICATION: NonNullable<Claim["adjudication"]> = {
  id: "ad111111-1111-4111-8111-111111111111",
  ruleset_version: "test",
  wording: "test",
  member: {
    plan: "smart",
    sum_insured: "1000000",
    age_at_admission: 40,
    first_policy_start: null,
    sources: {},
    notes: [],
  },
  billed: "108000.00",
  payable: "60000.00",
  deductions: [{ rule_id: "ROOM_RENT_LIMIT", clause_id: "4.1", amount: "48000.00" }],
  lines: [
    {
      position: 1,
      description: "Room rent",
      written: null,
      needs_a_look: false,
      category: "room_rent",
      item: null,
      category_source: "rules",
      citation: null,
      note: "",
      billed: "108000.00",
      payable: "60000.00",
      steps: [
        {
          rule_id: "ROOM_RENT_LIMIT",
          clause_id: "4.1",
          note: "INR 18,000 a day is above the limit of INR 10,000 a day",
          before: "108000.00",
          after: "60000.00",
        },
      ],
      source: roomRent,
    },
  ],
  steps: [],
  findings: [],
  answers: [],
  clauses: { "4.1": "Room rent is payable up to 1% of the sum insured per day." },
};

export const CLAIM: Claim = {
  id: "c1a11111-1111-4111-8111-111111111111",
  external_id: "CLM-T1",
  policy_number: "SH-12345",
  claim_type: "inpatient",
  network: true,
  network_from: null,
  status: "ready",
  progress: 100,
  stage: null,
  bad_file: null,
  unanswered: false,
  received_at: "2026-12-22T09:00:00Z",
  reviewer: null,
  review_started_at: null,
  pages: [
    { ...page, id: BILL, file: "bill.png", doc_type: "bill" },
    { ...page, id: CARD, file: "card.png", doc_type: "id_card" },
  ],
  fields: [FIELD],
  flags: [],
  draft: DRAFT,
  adjudication: ADJUDICATION,
  decision: null,
};

export const TOTAL_FLAG: Claim["flags"][number] = {
  code: "total_mismatch",
  reason: "Bill total does not match its line items",
  evidence: [{ label: "printed total", value: "INR 1,48,000", source: roomRent }],
};

/** The chat as it is where no model may be asked: the claim's page has no trace of it. */
export const NO_CHAT: Schemas["ClaimChat"] = { open: false, left: 0, questions: [] };

const DECIDED = { decided_by: "Asha Bhide", decided_at: "2026-12-22T10:00:00Z" };

/** The claim as it is once somebody has decided it. */
export function decided(claim: Claim, payable: string): Claim {
  const decision: NonNullable<Claim["decision"]> = {
    ...DECIDED,
    id: "dec11111-1111-4111-8111-111111111111",
    decision: "partial",
    payable,
    kind: "accepted",
    reason: "",
    reason_code: null,
    on_another_copy: false,
    core_reference: null,
    delivered_at: null,
    given_up: false,
  };
  return { ...claim, status: "decided", decision };
}

export function queueOf(...claims: Claim[]): Schemas["Queue"] {
  const items = claims.map((claim) => ({
    ...claim,
    patient: "Ravi Kumar",
    draft_decision: claim.draft?.decision ?? null,
    draft_payable: claim.draft?.payable ?? null,
    billed: "108000.00",
    flags: claim.flags.map((flag) => flag.code),
    decision: null,
    payable: null,
    decided_at: null,
    decided_by: null,
    given_up: false,
    late: false,
  }));
  return {
    items,
    total: items.length,
    page_size: 50,
    counts: { open: items.length, processing: 0, decided: 0, deleted: 0 },
  };
}
