import { type SubmitEvent, useEffect, useState } from "react";
import { useBlocker, useLocation, useNavigate } from "react-router";
import { Button } from "@/components/ui/button";
import { Confirm } from "@/components/Confirm";
import { Field } from "@/components/Field";
import { Notice } from "@/components/Notice";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/native-select";
import { BackToQueue } from "@/features/queue/components/BackToQueue";
import { useFocusRefused } from "@/lib/useFocusRefused";
import { type NewClaim, useUpload } from "../api/upload";
import { readPrefilled } from "../prefilled";
import { FilePicker } from "./FilePicker";

const EMPTY: NewClaim = { claimId: "", policyNumber: "", network: "", files: [] };

export function NewClaimPage() {
  const state: unknown = useLocation().state;
  const [claim, setClaim] = useState<NewClaim>({ ...EMPTY, ...readPrefilled(state) });
  const upload = useUpload();
  const navigate = useNavigate();
  const change = (next: Partial<NewClaim>) => setClaim((current) => ({ ...current, ...next }));
  const refused = upload.error?.fields ?? {};
  useFocusRefused(upload.error);
  const leaving = useBlocker(claim.files.length > 0 && !upload.isSuccess);
  const uploaded = upload.data?.id;
  useEffect(() => {
    if (uploaded) void navigate(`/claims/${uploaded}`);
  }, [uploaded, navigate]);

  function submit(event: SubmitEvent) {
    event.preventDefault();
    upload.mutate(claim);
  }

  return (
    <div className="mx-auto grid max-w-xl justify-items-start gap-2 p-4 sm:p-6">
      <title>New claim, Starr Health claims</title>
      <BackToQueue className="-ml-2.5" />
      <Card className="w-full">
        <form onSubmit={submit} className="grid gap-5 px-(--card-spacing)">
          <h1 className="text-2xl font-semibold">New claim</h1>
          <Field
            label="Claim id"
            hint="The number the core system knows this claim by"
            error={refused.claim_id && "Enter the claim's id, of at most 64 characters."}
          >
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
          <Field
            label="Policy number"
            error={refused.policy_number && "Enter the policy number, of at most 64 characters."}
          >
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
          <FilePicker
            files={claim.files}
            onChange={(files) => change({ files })}
            error={refused.files}
          />
          {upload.isError && Object.keys(refused).length === 0 && (
            <Notice tone="problem">{upload.error.message}</Notice>
          )}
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
      <Confirm
        isOpen={leaving.state === "blocked"}
        title="Leave without uploading?"
        about="The claim is not uploaded yet, and the files you chose are forgotten."
        yes="Leave"
        no="Stay here"
        onYes={() => leaving.proceed?.()}
        onNo={() => leaving.reset?.()}
      />
    </div>
  );
}
