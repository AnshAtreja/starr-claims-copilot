import { Trash2Icon } from "lucide-react";
import { IconText } from "@/components/IconText";
import { Notice } from "@/components/Notice";
import { Button } from "@/components/ui/button";
import { useRestoreClaim } from "../api/claim";

/** Stands where the decision was, while the claim is deleted. */
export function DeletedNote({ claimId }: { claimId: string }) {
  const restore = useRestoreClaim(claimId);
  return (
    <div className="grid appear gap-3">
      <div role="status">
        <p className="font-semibold">
          <IconText icon={Trash2Icon} colour="text-red">
            This claim is deleted
          </IconText>
        </p>
        <p className="text-muted-foreground">
          It is in no list but that of the deleted claims, and it cannot be decided.
        </p>
      </div>
      {restore.isError && <Notice tone="problem">{restore.error.message}</Notice>}
      <Button
        variant="outline"
        className="justify-self-start"
        busy={restore.isPending}
        onClick={() => restore.mutate()}
      >
        Restore it
      </Button>
    </div>
  );
}
