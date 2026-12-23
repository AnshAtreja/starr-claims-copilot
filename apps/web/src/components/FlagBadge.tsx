import { TriangleAlertIcon } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { type Flag, FLAGS } from "@/lib/words";

export function FlagBadge({ flag }: { flag: Flag }) {
  return (
    <Badge>
      <TriangleAlertIcon aria-hidden className="text-amber" /> {FLAGS[flag]}
    </Badge>
  );
}
