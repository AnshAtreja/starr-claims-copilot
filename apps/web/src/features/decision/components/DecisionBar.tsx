import { useEffect } from "react";
import { Button } from "@/components/ui/button";
import { Notice } from "@/components/Notice";
import type { DraftedClaim } from "@/features/claim/types";
import type { DecisionForm as Form } from "../hooks/useDecisionForm";
import { doIt } from "../words";
import { DecidedNote } from "./DecidedNote";
import { DecisionForm } from "./DecisionForm";

/** Always at the foot of the claim: accept the draft, decide otherwise, or see what was decided. */
export function DecisionBar({ claim, form }: { claim: DraftedClaim; form: Form }) {
  const { draft, decision } = claim;
  const problem = form.error && notBesideAControl(form);

  useEffect(() => {
    if (form.error) document.querySelector<HTMLElement>("main [aria-invalid=true]")?.focus();
  }, [form.error]);

  return (
    <section
      aria-label="Decision"
      className="sticky bottom-0 z-10 -mx-4 mt-auto -mb-4 bg-linear-to-t from-background from-70% to-transparent px-4 pb-4 sm:-mx-6 sm:-mb-6 sm:px-6 sm:pb-6"
    >
      <div className="grid max-h-[80dvh] gap-3 overflow-y-auto rounded-xl border bg-popover p-4 shadow-lg">
        {problem && <Notice tone="problem">{problem}</Notice>}
        {form.isOpen ? (
          <DecisionForm form={form} />
        ) : decision ? (
          <DecidedNote claim={claim} decision={decision} onChange={form.open} />
        ) : (
          <div className="flex flex-wrap items-center gap-3">
            <Button busy={form.isSending} onClick={form.acceptDraft}>
              {doIt(form.drafted.action, draft.payable)}
            </Button>
            <Button variant="outline" disabled={form.isSending} onClick={form.open}>
              Decide otherwise
            </Button>
          </div>
        )}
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
