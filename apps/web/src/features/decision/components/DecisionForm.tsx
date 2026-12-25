import { type SubmitEvent, useEffect, useRef } from "react";
import { Button } from "@/components/ui/button";
import { DecisionIcon } from "@/components/DecisionIcon";
import { Field } from "@/components/Field";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect } from "@/components/ui/native-select";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Textarea } from "@/components/ui/textarea";
import { useSession } from "@/features/session/api/session";
import { rupees } from "@/lib/format";
import { REASON_CODES } from "@/lib/words";
import type { Action, ReasonCode } from "../api/decisions";
import type { DecisionForm as Form } from "../hooks/useDecisionForm";
import { ACTIONS, doIt } from "../words";

export function DecisionForm({ form }: { form: Form }) {
  const { choice, change, error } = form;
  const limit = useSession().data?.limit;
  const first = useRef<HTMLElement>(null);

  // It has just opened, on the officer's request. On a phone it can be higher than what the papers
  // leave free, and its buttons must not be below the edge.
  useEffect(() => {
    first.current?.focus();
    const end = first.current?.closest("section")?.getBoundingClientRect().bottom ?? 0;
    if (end > window.innerHeight) window.scrollBy(0, end - window.innerHeight);
  }, []);

  function submit(event: SubmitEvent) {
    event.preventDefault();
    form.submit();
  }

  return (
    <form onSubmit={submit} className="grid gap-4">
      <fieldset>
        <legend className="mb-2 font-semibold">Your decision</legend>
        <RadioGroup
          value={choice.action}
          onValueChange={(action: Action) => change({ action })}
          className="flex flex-wrap gap-2"
        >
          {ACTIONS.map(({ action, name, look }) => (
            <Label
              key={action}
              className="flex-1 justify-center gap-1.5 rounded-lg border px-2 py-2.5 hover:bg-muted has-data-checked:border-foreground"
            >
              <RadioGroupItem ref={choice.action === action ? first : undefined} value={action} />
              <DecisionIcon decision={look} />
              {name}
            </Label>
          ))}
        </RadioGroup>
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
            <Input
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
          <NativeSelect
            {...control}
            className="w-full"
            value={choice.reasonCode}
            onChange={(event) => change({ reasonCode: event.target.value as ReasonCode | "" })}
          >
            <option value="">Choose a reason</option>
            {Object.entries(REASON_CODES).map(([code, words]) => (
              <option key={code} value={code}>
                {words}
              </option>
            ))}
          </NativeSelect>
        )}
      </Field>
      <Field
        label="In your words"
        error={error?.fields.reason}
        hint="Goes to the core system with the decision, and stays in the claim's history."
      >
        {(control) => (
          <Textarea
            {...control}
            rows={2}
            maxLength={500}
            value={choice.reason}
            onChange={(event) => change({ reason: event.target.value })}
          />
        )}
      </Field>
      <div className="flex flex-wrap gap-3">
        <Button type="submit" busy={form.isSending}>
          {doIt(choice.action, choice.amount)}
        </Button>
        <Button variant="outline" onClick={form.close}>
          Cancel
        </Button>
      </div>
    </form>
  );
}
