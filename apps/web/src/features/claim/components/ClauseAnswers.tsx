import { BookOpenTextIcon } from "lucide-react";
import { ClauseText } from "@/components/ClauseText";
import { Section } from "@/components/Section";
import { sentence } from "@/lib/format";
import type { Adjudication } from "../types";

const QUESTIONS: Record<Adjudication["answers"][number]["question"], string> = {
  listed_condition: "Is it a condition with a waiting period?",
  accident: "Was it an accident?",
  exclusion: "Does the policy exclude the treatment?",
};

/** Where the wording had to be interpreted: the answer, who gave it, and the words it rests on. */
export function ClauseAnswers({ adjudication }: { adjudication: Adjudication }) {
  const { answers, clauses } = adjudication;
  if (answers.length === 0) return null;
  return (
    <Section
      title="How the policy was read"
      icon={BookOpenTextIcon}
      colour="text-blue"
      hint={
        <p>
          Questions that the bill alone does not answer. An answer counts only with words that stand
          in the policy.
        </p>
      }
    >
      {answers.map(({ question, applies, item, source, citation, note }) => (
        <div key={question} className="grid gap-2">
          <p>
            <span className="font-medium">{QUESTIONS[question]}</span>{" "}
            {applies === null ? "Not settled" : applies ? "Yes" : "No"}
            {item && `: ${item}`} <span className="text-muted-foreground">({source})</span>
          </p>
          {note && <p>{sentence(note)}</p>}
          {citation && (
            <ClauseText
              id={citation.clause_id}
              text={clauses[citation.clause_id]}
              quote={citation.quote}
            />
          )}
        </div>
      ))}
    </Section>
  );
}
