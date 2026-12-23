import { type SubmitEvent, useState } from "react";
import { useNavigate } from "react-router";
import { Button } from "@/components/ui/Button";
import { Field } from "@/components/ui/Field";
import { Notice } from "@/components/ui/Notice";
import { Select } from "@/components/ui/Select";
import { type NewClaim, useUpload } from "../api/upload";
import { FilePicker } from "./FilePicker";

const EMPTY: NewClaim = { claimId: "", policyNumber: "", network: "", files: [] };

export function NewClaimPage() {
  const [claim, setClaim] = useState(EMPTY);
  const upload = useUpload();
  const navigate = useNavigate();
  const change = (next: Partial<NewClaim>) => setClaim((current) => ({ ...current, ...next }));

  function submit(event: SubmitEvent) {
    event.preventDefault();
    upload.mutate(claim, { onSuccess: ({ id }) => void navigate(`/claims/${id}`) });
  }

  return (
    <div className="px-4 py-4 sm:px-6">
      <title>New claim, Starr Health claims</title>
      <form onSubmit={submit} className="grid max-w-xl gap-5 rounded-paper bg-sheet p-8">
        <h1 className="text-title font-semibold font-stretch-semi-expanded">New claim</h1>
        {upload.isError && <Notice tone="problem">{upload.error.message}</Notice>}
        <Field label="Claim id" hint="The number the core system knows this claim by">
          {(control) => (
            <input
              {...control}
              required
              maxLength={64}
              value={claim.claimId}
              onChange={(event) => change({ claimId: event.target.value })}
            />
          )}
        </Field>
        <Field label="Policy number">
          {(control) => (
            <input
              {...control}
              required
              maxLength={64}
              value={claim.policyNumber}
              onChange={(event) => change({ policyNumber: event.target.value })}
            />
          )}
        </Field>
        <Field label="Is it a network hospital?">
          {(control) => (
            <Select
              {...control}
              value={claim.network}
              onChange={(event) => change({ network: event.target.value as NewClaim["network"] })}
            >
              <option value="">Not known</option>
              <option value="true">Yes</option>
              <option value="false">No</option>
            </Select>
          )}
        </Field>
        <FilePicker files={claim.files} onChange={(files) => change({ files })} />
        <Button
          type="submit"
          look="primary"
          className="justify-self-start"
          disabled={claim.files.length === 0}
          busy={upload.isPending}
        >
          Upload the claim
        </Button>
      </form>
    </div>
  );
}
