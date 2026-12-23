import { Progress as ProgressPrimitive } from "@base-ui/react/progress";

export function Progress(props: ProgressPrimitive.Root.Props) {
  return (
    <ProgressPrimitive.Root {...props}>
      <ProgressPrimitive.Track className="h-1.5 overflow-hidden rounded-full bg-secondary">
        <ProgressPrimitive.Indicator className="h-full bg-primary transition-all" />
      </ProgressPrimitive.Track>
    </ProgressPrimitive.Root>
  );
}
