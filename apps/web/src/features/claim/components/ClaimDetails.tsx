import { sentence } from "@/lib/format";
import { pageName } from "@/lib/words";
import { fieldLabel, fieldValue, inReadingOrder } from "../fields";
import type { ClaimField } from "../types";
import { Section } from "./Section";
import { SourceLink } from "./SourceLink";

export function ClaimDetails({ fields }: { fields: ClaimField[] }) {
  return (
    <Section title="What the papers say">
      <dl className="grid gap-y-2.5 sm:grid-cols-[9rem_1fr]">
        {inReadingOrder(fields).map((field) => (
          <Detail key={field.name} field={field} />
        ))}
      </dl>
    </Section>
  );
}

function Detail({ field }: { field: ClaimField }) {
  const { name, value, needs_a_look, reason, source, candidates } = field;
  const label = fieldLabel(name);
  const disagree = new Set(candidates.map((candidate) => candidate.value)).size > 1;
  return (
    <>
      <dt className="text-soft">{label}</dt>
      <dd>
        {value === null ? (
          <span className="font-medium text-pencil">Not found</span>
        ) : (
          <SourceLink id={`field-${name}`} label={label} source={source}>
            {fieldValue(name, value)}
          </SourceLink>
        )}
        {needs_a_look && (
          <span className="ml-3 font-medium text-pencil">Hard to read, please check</span>
        )}
        <p className="text-small text-soft">{sentence(reason)}</p>
        {disagree && (
          <ul className="mt-1 grid gap-0.5">
            {candidates.map((candidate, index) => (
              <li key={`${candidate.doc_type}-${index}`}>
                {pageName(candidate.doc_type)}:{" "}
                <SourceLink id={`field-${name}-${index}`} label={label} source={candidate.source}>
                  {fieldValue(name, candidate.value)}
                </SourceLink>
              </li>
            ))}
          </ul>
        )}
      </dd>
    </>
  );
}
