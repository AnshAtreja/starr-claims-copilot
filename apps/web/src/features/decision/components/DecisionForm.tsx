import { type ReactNode, type SubmitEvent, useEffect, useId, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Confirm } from "@/components/Confirm";
import { DecisionIcon } from "@/components/DecisionIcon";
import { Field } from "@/components/Field";
import { Hint } from "@/components/Hint";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect } from "@/components/ui/native-select";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Textarea } from "@/components/ui/textarea";
import type { DraftedClaim } from "@/features/claim/types";
import { useSession } from "@/features/session/api/session";
import { rupees } from "@/lib/format";
import { DECISIONS, REASON_CODES } from "@/lib/words";
import type { Action, ReasonCode } from "../api/decisions";
import type { DecisionForm as Form } from "../hooks/useDecisionForm";
import { ACTIONS, doIt } from "../words";

interface Props {
  claim: DraftedClaim;
  form: Form;
  aside: ReactNode;
}

export function DecisionForm({ claim, form, aside }: Props) {
  const { choice, change, error } = form;
  const does = doIt(choice.action, choice.amount);
  const limit = useSession().data?.limit;
  const title = useId();
  const first = useRef<HTMLElement>(null);
  const [isAsking, setAsking] = useState(false);

  // It has just opened, on the officer's request, and is still unfolding.
  useEffect(() => first.current?.focus({ preventScroll: true }), []);

  function submit(event: SubmitEvent) {
    event.preventDefault();
    setAsking(true);
  }

  return (
    <form onSubmit={submit} className="grid gap-4">
      <div>
        <div className="mb-2 flex items-center gap-2">
          <h3 id={title} className="font-semibold">
            Your decision
          </h3>
          <Hint about="Pay, reject or query">
            {ACTIONS.map(({ action, name, means }) => (
              <p key={action}>
                <span className="font-medium">{name}</span>: {means}
              </p>
            ))}
          </Hint>
        </div>
        <RadioGroup
          aria-labelledby={title}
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
      </div>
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
      <div className="flex flex-wrap gap-2">
        <Button type="submit" busy={form.isSending}>
          {does}
        </Button>
        <Button variant="outline" onClick={form.close}>
          Cancel
        </Button>
        <div className="ml-auto">{aside}</div>
      </div>
      <Confirm
        isOpen={isAsking}
        title={`${does}?`}
        about={whatFollows(claim)}
        yes={does}
        onYes={() => {
          setAsking(false);
          form.submit();
        }}
        onNo={() => setAsking(false)}
      />
    </form>
  );
}

function whatFollows({ draft, decision }: DraftedClaim): string {
  const before = decision ?? draft;
  const was = `${DECISIONS[before.decision]}, ${rupees(before.payable)}`;
  return decision
    ? `It replaces the decision made before (${was}), here and in the core system.`
    : `It goes to the core system in place of the draft (${was}).`;
}
