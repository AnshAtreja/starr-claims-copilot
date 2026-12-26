import { Skeleton } from "@/components/ui/skeleton";

const WIDTHS = ["w-1/2", "w-full", "w-5/6", "w-full", "w-2/3", "w-full"];

/** Printed lines, for a page that is on its way. Paper is white in both looks, so their grey is the
 * same in both. */
export function PageSkeleton() {
  return (
    <div className="grid gap-4 px-[8%] py-[6%]">
      {WIDTHS.map((width, index) => (
        <Skeleton key={index} className={`bg-ink/10 ${width}`} />
      ))}
    </div>
  );
}
