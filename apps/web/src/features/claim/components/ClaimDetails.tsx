import { CircleAlertIcon, ScanTextIcon } from "lucide-react";
import { IconText } from "@/components/IconText";
import { InHindi } from "@/components/InHindi";
import { Section } from "@/components/Section";
import { sentence } from "@/lib/format";
import { pageName } from "@/lib/words";
import { fieldLabel, fieldValue, inReadingOrder } from "../fields";
import type { ClaimField } from "../types";
import { CompareWithPage } from "./CompareWithPage";
import { SourceLink } from "./SourceLink";

export function ClaimDetails({ fields }: { fields: ClaimField[] }) {
  return (
    <Section
      title="What the papers say"
      icon={ScanTextIcon}
      colour="text-teal"
      hint={
        <p>
          Press a value to see where it stands on the page. &ldquo;Compare with the page&rdquo;
          means that it was hard to read.
        </p>
      }
    >
      <dl className="grid gap-y-2.5 sm:grid-cols-[9rem_1fr]">
        {inReadingOrder(fields).map((field) => (
          <Detail key={field.name} field={field} />
        ))}
      </dl>
    </Section>
  );
}

function Detail({ field }: { field: ClaimField }) {
  const { name, value, written, needs_a_look, reason, source, candidates } = field;
  const label = fieldLabel(name);
  const disagree = new Set(candidates.map((candidate) => candidate.value)).size > 1;
  return (
    <>
      <dt className="text-muted-foreground">{label}</dt>
      <dd>
        {value === null ? (
          <IconText icon={CircleAlertIcon} colour="text-red">
            Not found
          </IconText>
        ) : (
          <SourceLink id={`field-${name}`} label={label} source={source}>
            {fieldValue(name, value)}
          </SourceLink>
        )}
        {needs_a_look && (
          <span className="ml-3">
            <CompareWithPage />
          </span>
        )}
        {written && <InHindi>{written}</InHindi>}
        <p className="text-muted-foreground">{sentence(reason)}</p>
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
