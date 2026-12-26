import { Button } from "@/components/ui/button";
import { Notice } from "@/components/Notice";

interface Props {
  what: string;
  why: string;
  isTrying: boolean;
  onRetry: () => unknown;
}

/** Says what is missing on the screen and why, and tries again. While the server is away this is not
 * shown: then everything tries again by itself (`queryClient.ts`). */
export function CouldNotLoad({ what, why, isTrying, onRetry }: Props) {
  return (
    <div className="grid justify-items-start gap-3">
      <Notice tone="problem">
        {what} could not be loaded. {why}
      </Notice>
      <Button variant="outline" busy={isTrying} onClick={() => void onRetry()}>
        Try again
      </Button>
    </div>
  );
}
