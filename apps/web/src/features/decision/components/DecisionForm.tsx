import { type SubmitEvent, useEffect, useRef } from "react";
import { Button } from "@/components/ui/Button";
import { Field } from "@/components/ui/Field";
import { Select } from "@/components/ui/Select";
import { useSession } from "@/features/session/api/session";
import { rupees } from "@/lib/format";
import { REASON_CODES } from "@/lib/words";
import type { ReasonCode } from "../api/decisions";
import type { DecisionForm as Form } from "../hooks/useDecisionForm";
import { ACTIONS, doIt } from "../words";

export function DecisionForm({ form }: { form: Form }) {
  const { choice, change, error } = form;
  const limit = useSession().data?.limit;
  const first = useRef<HTMLInputElement>(null);
  useEffect(() => first.current?.focus(), []); // it has just opened, on the officer's request

  function submit(event: SubmitEvent) {
    event.preventDefault();
    form.submit();
  }

  return (
    <form onSubmit={submit} className="grid gap-4">
      <fieldset className="flex flex-wrap items-center gap-x-6 gap-y-2">
        <legend className="mb-1 font-semibold">Your decision</legend>
        {ACTIONS.map(({ action, name }) => (
          <label key={action} className="flex items-center gap-2">
            <input
              ref={choice.action === action ? first : undefined}
              type="radio"
              name="action"
              checked={choice.action === action}
              onChange={() => change({ action })}
              className="size-4 accent-sign"
            />
            {name}
          </label>
        ))}
      </fieldset>
      {choice.action === "pay" && (
        <Field
          label="Amount in rupees"
          error={error?.fields.amount}
          hint={
            limit
              ? `Above ${rupees(limit)}, an amount other than the draft's needs a supervisor.`
              : undefined
          }
        >
          {(control) => (
            <input
              {...control}
              inputMode="numeric"
              value={choice.amount}
              onChange={(event) => change({ amount: event.target.value })}
            />
          )}
        </Field>
      )}
      <Field label="Why not as drafted" error={error?.fields.reason_code}>
        {(control) => (
          <Select
            {...control}
            value={choice.reasonCode}
            onChange={(event) => change({ reasonCode: event.target.value as ReasonCode | "" })}
          >
            <option value="">Choose a reason</option>
            {Object.entries(REASON_CODES).map(([code, words]) => (
              <option key={code} value={code}>
                {words}
              </option>
            ))}
          </Select>
        )}
      </Field>
      <Field
        label="In your words"
        error={error?.fields.reason}
        hint="Goes to the core system with the decision, and stays in the claim's history."
      >
        {(control) => (
          <textarea
            {...control}
            rows={2}
            maxLength={500}
            value={choice.reason}
            onChange={(event) => change({ reason: event.target.value })}
          />
        )}
      </Field>
      <div className="flex flex-wrap gap-3">
        <Button type="submit" look="primary" busy={form.isSending}>
          {doIt(choice.action, choice.amount)}
        </Button>
        <Button onClick={form.close}>Cancel</Button>
      </div>
    </form>
  );
}
