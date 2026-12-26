import { useEffect, useState } from "react";
import { LinesSkeleton } from "@/components/Skeletons";

const LONG_MS = 20_000; // most answers are there within ten seconds

/** An answer is on its way. The copilot asks a second model when the first is silent, which can take
 * a few minutes: nobody should have to guess whether to wait for it. */
export function Waiting() {
  const [isLong, setLong] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setLong(true), LONG_MS);
    return () => clearTimeout(timer);
  }, []);
  return (
    <div className="grid gap-3">
      <p className="text-muted-foreground">
        {isLong
          ? "This takes longer than usual. You can go on with the claim: the answer appears here."
          : "Looking through the claim"}
      </p>
      <LinesSkeleton lines={3} />
    </div>
  );
}
