import { SectionSkeleton } from "@/components/Skeletons";
import { Skeleton } from "@/components/ui/skeleton";
import { PageSkeleton } from "./PageSkeleton";

/** A claim before it is there: its papers and its working, where ClaimDesk puts them. */
export function ClaimSkeleton() {
  return (
    <div className="beside:grid beside:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
      <div className="flex h-(--papers) flex-col border-b lg:h-[calc(100dvh-var(--away)-var(--top-bar))] beside:border-r beside:border-b-0 beside:max-lg:h-[calc(100dvh-var(--away))]">
        <div className="flex gap-3 px-4 py-3">
          <Skeleton className="h-10 w-20" />
          <Skeleton className="h-10 w-28" />
        </div>
        <div className="min-h-0 grow overflow-hidden border-t bg-secondary p-3 sm:p-5">
          <div className="aspect-[1/1.4] bg-paper shadow-md">
            <PageSkeleton />
          </div>
        </div>
      </div>
      <div className="grid content-start gap-4 p-4 sm:p-6">
        <div className="grid gap-3">
          <Skeleton className="h-7 w-64 max-w-full" />
          <Skeleton className="w-48" />
        </div>
        <SectionSkeleton lines={4} hasFigure />
        <SectionSkeleton lines={6} />
      </div>
    </div>
  );
}
