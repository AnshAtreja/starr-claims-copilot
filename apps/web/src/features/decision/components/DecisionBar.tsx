import { cn } from "cn";
import type { ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { Hint } from "@/components/Hint";
import { Notice } from "@/components/Notice";
import { Unfold } from "@/components/Unfold";
import type { DraftedClaim } from "@/features/claim/types";
import { useFocusRefused } from "@/lib/useFocusRefused";
import type { DecisionForm as Form } from "../hooks/useDecisionForm";
import { doIt } from "../words";
import { DecidedNote } from "./DecidedNote";
import { DecisionForm } from "./DecisionForm";

interface Props {
  claim: DraftedClaim;
  form: Form;
  aside: ReactNode; // what else can be done here, at the end of the buttons
  className: string;
}

/** Accept the draft, decide otherwise, or see what was decided. */
export function DecisionBar({ claim, form, aside, className }: Props) {
  const { draft, decision } = claim;
  const accept = doIt(form.drafted.action, draft.payable);
  const problem = form.error && notBesideAControl(form);
  useFocusRefused(form.error);

  return (
    <section
      aria-label="Decision"
      className={cn(
        "@container grid max-h-[80dvh] shrink-0 gap-3 overflow-y-auto rounded-xl border bg-popover p-3 shadow-lg sm:p-4",
        className,
      )}
    >
      {problem && <Notice tone="problem">{problem}</Notice>}
      <div>
        <Unfold isOpen={form.isOpen}>
          <DecisionForm claim={claim} form={form} aside={aside} />
        </Unfold>
        <Unfold isOpen={!form.isOpen}>
          {decision ? (
            <DecidedNote claim={claim} decision={decision} onChange={form.open} aside={aside} />
          ) : (
            <div className="flex flex-wrap items-center gap-2">
              <Button busy={form.isSending} onClick={form.acceptDraft}>
                {accept}
              </Button>
              <Button variant="outline" disabled={form.isSending} onClick={form.open}>
                Decide otherwise
              </Button>
              {/* On a phone the buttons take the whole line, and the form has its own hint. */}
              <span className="inline-flex @max-sm:hidden">
                <Hint about="Your decision">
                  <p>
                    <span className="font-medium">{accept}</span> accepts the copilot&apos;s draft
                    as it is and sends it to the core system.
                  </p>
                  <p>
                    <span className="font-medium">Decide otherwise</span> lets you pay another
                    amount, reject the claim or raise a query. You say why.
                  </p>
                </Hint>
              </span>
              <div className="ml-auto">{aside}</div>
            </div>
          )}
        </Unfold>
      </div>
    </section>
  );
}

/** A message stands beside its control. What has no control on the screen now is said here. */
function notBesideAControl({ error, isOpen, choice }: Form): string | undefined {
  const fields = Object.entries(error?.fields ?? {});
  if (fields.length === 0) return error?.message;
  const amount = choice.action === "pay" ? ["amount"] : [];
  const controls = isOpen ? ["reason", "reason_code", ...amount] : [];
  const others = fields.filter(([field]) => !controls.includes(field));
  return others.map(([, message]) => message).join(". ");
}
