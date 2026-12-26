import { InboxIcon, SearchXIcon } from "lucide-react";
import { Link } from "react-router";
import { Blank } from "@/components/Blank";
import { Button } from "@/components/ui/button";
import { buttonVariants } from "@/components/ui/button";
import type { View } from "../api/queue";

const NOTHING: Record<View, string> = {
  open: "No claim is waiting for a decision.",
  processing: "No claim is being read.",
  decided: "No claim has been decided yet.",
  deleted: "No claim is deleted.",
};

interface Props {
  view: View;
  isNarrowed: boolean;
  onWiden: () => void;
}

export function EmptyQueue({ view, isNarrowed, onWiden }: Props) {
  if (isNarrowed) {
    return (
      <Blank icon={SearchXIcon} colour="text-blue" title="No claim here fits the search.">
        <Button variant="outline" onClick={onWiden}>
          Show them all
        </Button>
      </Blank>
    );
  }
  return (
    <Blank icon={InboxIcon} colour="text-blue" title={NOTHING[view]}>
      <Link to="/claims/new" className={buttonVariants({ variant: "outline" })}>
        Upload a claim
      </Link>
    </Blank>
  );
}
