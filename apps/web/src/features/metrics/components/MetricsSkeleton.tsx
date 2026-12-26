import { SectionSkeleton } from "@/components/Skeletons";
import { Skeleton } from "@/components/ui/skeleton";

/** The metrics before they are there, in the places where MetricsPage puts them. */
export function MetricsSkeleton() {
  return (
    <div className="mx-auto grid max-w-6xl grid-cols-1 gap-4 p-4 sm:p-6">
      <div className="flex justify-between gap-4">
        <Skeleton className="h-9 w-32" />
        <Skeleton className="h-9 w-40" />
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <SectionSkeleton lines={3} hasFigure />
        <SectionSkeleton lines={3} hasFigure />
      </div>
      <div className="grid grid-cols-2 gap-4 max-lg:*:first:col-span-2 lg:grid-cols-3">
        {Array.from({ length: 3 }, (_, index) => (
          <SectionSkeleton key={index} lines={2} />
        ))}
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <SectionSkeleton lines={4} />
        <SectionSkeleton lines={4} />
      </div>
    </div>
  );
}
