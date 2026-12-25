import { TriangleAlertIcon } from "lucide-react";
import { IconText } from "@/components/IconText";

/** Beside a value that nobody should take without looking at the page. */
export function CompareWithPage() {
  return (
    <IconText icon={TriangleAlertIcon} colour="text-amber">
      Compare with the page
    </IconText>
  );
}
