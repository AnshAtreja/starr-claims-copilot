import { Link } from "react-router";
import { Button } from "@/components/ui/Button";
import type { View } from "../api/queue";

const NOTHING: Record<View, string> = {
  open: "No claim is waiting for a decision.",
  processing: "No claim is being read.",
  decided: "No claim has been decided yet.",
};

interface Props {
  view: View;
  isNarrowed: boolean;
  onWiden: () => void;
}

export function EmptyQueue({ view, isNarrowed, onWiden }: Props) {
  return (
    <div className="grid justify-items-start gap-3 px-6 py-12">
      <p className="text-lead">{isNarrowed ? "No claim here fits the search." : NOTHING[view]}</p>
      {isNarrowed ? (
        <Button onClick={onWiden}>Show them all</Button>
      ) : (
        <Link to="/claims/new" className="font-medium underline underline-offset-4">
          Upload a claim
        </Link>
      )}
    </div>
  );
}
