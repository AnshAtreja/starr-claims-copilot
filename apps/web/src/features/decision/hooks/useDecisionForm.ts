import { useState } from "react";
import type { DraftedClaim } from "@/features/claim/types";
import type { Flag } from "@/lib/words";
import { type Action, type ReasonCode, useDecide } from "../api/decisions";

export interface Choice {
  action: Action;
  amount: string; // as typed
  reason: string;
  reasonCode: ReasonCode | "";
}

export type DecisionForm = ReturnType<typeof useDecisionForm>;

/** What the officer is about to decide. The server judges it and says what is missing; nothing is
 * checked here, so the rules are in one place. What was typed stays while the form is closed. */
export function useDecisionForm(
  claim: DraftedClaim,
  isOpen: boolean,
  setOpen: (isOpen: boolean) => void,
) {
  const [checkedFlags, setCheckedFlags] = useState<readonly Flag[]>([]);
  const drafted = asDrafted(claim);
  const [choice, setChoice] = useState(drafted);
  const calculation = claim.adjudication?.id ?? null;
  const [lastSeen, setLastSeen] = useState(calculation);
  const decide = useDecide(claim.id);

  // Worked out again while it was on the screen: the amount to start from is the new one.
  if (calculation !== lastSeen) {
    setLastSeen(calculation);
    setChoice((current) => ({ ...current, amount: drafted.amount }));
  }

  function submit({ action, amount, reason, reasonCode }: Choice) {
    decide.mutate(
      {
        action,
        amount: action === "pay" ? amount.replace(/[₹,\s]/g, "") || null : null,
        reason,
        reason_code: reasonCode || null,
        checked_flags: [...checkedFlags],
        adjudication_id: calculation,
        replaces: claim.decision?.id ?? null,
      },
      {
        onSuccess: () => {
          setOpen(false);
          setCheckedFlags([]);
          setChoice(drafted);
        },
      },
    );
  }

  return {
    isOpen,
    open: () => setOpen(true),
    close: () => {
      setOpen(false);
      decide.reset();
    },
    checkedFlags,
    checkFlag: (flag: Flag, checked: boolean) =>
      setCheckedFlags((flags) => [...flags.filter((f) => f !== flag), ...(checked ? [flag] : [])]),
    drafted,
    choice,
    change: (next: Partial<Choice>) => setChoice((current) => ({ ...current, ...next })),
    acceptDraft: () => submit(drafted),
    submit: () => submit(choice),
    isSending: decide.isPending,
    error: decide.error,
  };
}

function asDrafted({ draft }: DraftedClaim): Choice {
  const pays = draft.decision === "approve" || draft.decision === "partial";
  return {
    action: draft.decision === "reject" || draft.decision === "query" ? draft.decision : "pay",
    amount: pays || draft.decision === "query" ? String(Number(draft.payable)) : "",
    reason: "",
    reasonCode: "",
  };
}
