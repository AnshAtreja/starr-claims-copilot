import { type SubmitEvent, useState } from "react";
import { useNavigate } from "react-router";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/Field";
import { Notice } from "@/components/Notice";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/native-select";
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
    <div className="mx-auto max-w-xl p-4 sm:p-6">
      <title>New claim, Starr Health claims</title>
      <Card>
        <form onSubmit={submit} className="grid gap-5 px-(--card-spacing)">
          <h1 className="text-2xl font-semibold">New claim</h1>
          {upload.isError && <Notice tone="problem">{upload.error.message}</Notice>}
          <Field label="Claim id" hint="The number the core system knows this claim by">
            {(control) => (
              <Input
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
              <Input
                {...control}
                required
                maxLength={64}
                value={claim.policyNumber}
                onChange={(event) => change({ policyNumber: event.target.value })}
              />
            )}
          </Field>
          <Field
            label="Is it a network hospital?"
            hint="If you do not know, you are asked again when the co-pay depends on it"
          >
            {(control) => (
              <NativeSelect
                {...control}
                className="w-full"
                value={claim.network}
                onChange={(event) => change({ network: event.target.value as NewClaim["network"] })}
              >
                <option value="">Not known</option>
                <option value="true">Yes</option>
                <option value="false">No</option>
              </NativeSelect>
            )}
          </Field>
          <FilePicker files={claim.files} onChange={(files) => change({ files })} />
          <Button
            type="submit"
            className="justify-self-start"
            disabled={claim.files.length === 0}
            busy={upload.isPending}
          >
            Upload the claim
          </Button>
        </form>
      </Card>
    </div>
  );
}
