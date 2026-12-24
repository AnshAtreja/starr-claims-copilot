import { day, fromCode, rupees, sentence } from "@/lib/format";
import type { ClaimField, DraftedClaim, Spot } from "./types";

interface Shown {
  label: string;
  write?: (value: string) => string;
}

/** In the order an officer reads them. A field the server adds later comes last, under its name. */
const FIELDS: Record<string, Shown> = {
  patient_name: { label: "Patient" },
  age: { label: "Age" },
  date_of_birth: { label: "Date of birth", write: day },
  policy_number: { label: "Policy number" },
  plan: { label: "Plan" },
  sum_insured: { label: "Sum insured", write: rupees },
  hospital: { label: "Hospital" },
  admission_date: { label: "Admitted", write: day },
  discharge_date: { label: "Discharged", write: day },
  day_care: { label: "Type of stay", write: sentence },
  diagnosis: { label: "Diagnosis" },
  icd10: { label: "ICD-10 code" },
  procedure: { label: "Treatment" },
  total_billed: { label: "Total billed", write: rupees },
};
const ORDER = Object.keys(FIELDS);

export function fieldLabel(name: string): string {
  return FIELDS[name]?.label ?? fromCode(name);
}

export function fieldValue(name: string, value: string): string {
  return FIELDS[name]?.write?.(value) ?? value;
}

export function inReadingOrder(fields: ClaimField[]): ClaimField[] {
  const rank = (field: ClaimField) => (ORDER.indexOf(field.name) + ORDER.length) % ORDER.length;
  const known = fields.filter((f) => f.name in FIELDS).sort((a, b) => rank(a) - rank(b));
  return [...known, ...fields.filter((field) => !(field.name in FIELDS))];
}

/** Every value of the claim that has a place on a page. */
export function spotsOf(claim: DraftedClaim): Spot[] {
  const fields = claim.fields.map((field) => ({
    key: `field-${field.name}`,
    label: fieldLabel(field.name),
    source: field.source,
  }));
  const lines = (claim.adjudication?.lines ?? []).map((line) => ({
    key: `line-${line.position}`,
    label: line.description,
    source: line.source,
  }));
  return [...lines, ...fields].filter((spot): spot is Spot => Boolean(spot.source?.box));
}
