import { Trash2Icon } from "lucide-react";
import { useState } from "react";
import { Confirm } from "@/components/Confirm";
import { Field } from "@/components/Field";
import { IconButton } from "@/components/IconButton";
import { Textarea } from "@/components/ui/textarea";
import { useDeleteClaim } from "../api/claim";
import type { Claim } from "../types";

/** As the server has it (deleted_claims.py): not once it was decided, nor while it is being read. */
const DELETABLE = ["ready", "in_review", "failed"];

/** Takes a claim that should not be here out of the lists, after asking why. */
export function DeleteClaim({ claim }: { claim: Claim }) {
  const [isAsking, setAsking] = useState(false);
  const [reason, setReason] = useState("");
  const remove = useDeleteClaim(claim.id);
  if (!DELETABLE.includes(claim.status)) return null;

  function leave() {
    setAsking(false);
    remove.reset();
  }

  return (
    <>
      <IconButton label="Delete this claim" onClick={() => setAsking(true)}>
        <Trash2Icon className="text-red" />
      </IconButton>
      <Confirm
        isOpen={isAsking}
        title={`Delete ${claim.external_id}?`}
        about="It leaves the queue and the metrics. Its papers and its history are kept, so it can be restored from the queue's list of deleted claims."
        yes="Delete the claim"
        busy={remove.isPending}
        onYes={() => remove.mutate(reason, { onSuccess: leave })}
        onNo={leave}
      >
        <Field
          label="Why is it deleted?"
          hint="Stays in the claim's history, with your name."
          error={remove.error ? (remove.error.fields.reason ?? remove.error.message) : undefined}
        >
          {(control) => (
            <Textarea
              {...control}
              required
              rows={2}
              maxLength={500}
              value={reason}
              onChange={(event) => setReason(event.target.value)}
            />
          )}
        </Field>
      </Confirm>
    </>
  );
}
