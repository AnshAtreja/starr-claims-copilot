import { cn } from "cn";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";

const WIDTHS = ["w-full", "w-5/6", "w-2/3"];

/** Lines of text, of different lengths. */
export function LinesSkeleton({ lines }: { lines: number }) {
  return (
    <div className="grid gap-3">
      {Array.from({ length: lines }, (_, index) => (
        <Skeleton key={index} className={WIDTHS[index % WIDTHS.length]} />
      ))}
    </div>
  );
}

interface Props {
  lines: number;
  hasFigure?: boolean; // a big number above the lines
  className?: string;
}

/** A section of a page (Section). */
export function SectionSkeleton({ lines, hasFigure = false, className }: Props) {
  return (
    <Card className={cn("gap-4", className)}>
      <CardContent className="gap-5">
        <Skeleton className="h-5 w-40 max-w-full" />
        {hasFigure && <Skeleton className="h-12 w-48" />}
        <LinesSkeleton lines={lines} />
      </CardContent>
    </Card>
  );
}
