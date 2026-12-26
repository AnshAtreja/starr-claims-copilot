import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";

const CELLS = ["w-20", "w-32", "w-20", "w-16", "w-20", "w-20", "w-20", "w-28"];

/** The queue before its claims are there: rows, or a few lines each where the window is narrow. */
export function QueueSkeleton({ rows }: { rows: number }) {
  return (
    <Card className="gap-0 divide-y py-0">
      <div className="h-10 bg-muted max-columns:hidden" />
      {Array.from({ length: rows }, (_, row) => (
        <div key={row}>
          <div className="flex h-12 items-center justify-between gap-6 px-6 max-columns:hidden">
            {CELLS.map((width, cell) => (
              <Skeleton key={cell} className={width} />
            ))}
          </div>
          <div className="grid gap-3 px-4 py-4 columns:hidden">
            {["w-36", "w-28"].map((width) => (
              <div key={width} className="flex justify-between gap-6">
                <Skeleton className={width} />
                <Skeleton className="w-20" />
              </div>
            ))}
          </div>
        </div>
      ))}
    </Card>
  );
}
