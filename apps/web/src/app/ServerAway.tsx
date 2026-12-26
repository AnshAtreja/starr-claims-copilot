import { useIsFetching } from "@tanstack/react-query";
import { CloudOffIcon } from "lucide-react";
import { IconText } from "@/components/IconText";

/** A line above everything, for as long as the server does not answer. One request that got lost is
 * no reason for it. The page makes room for it (`--away` in index.css). */
export function ServerAway() {
  const waiting = useIsFetching({
    type: "active",
    predicate: ({ state }) =>
      state.fetchFailureCount > 1 && Boolean(state.fetchFailureReason?.isAway),
  });
  if (waiting === 0) return null;
  return (
    <p
      role="alert"
      data-away
      className="sticky appear top-0 z-30 flex h-(--away) items-center justify-center border-b bg-card px-2 text-sm font-medium"
    >
      <IconText icon={CloudOffIcon} colour="text-amber">
        The server does not answer. Trying again.
        <span className="font-normal max-md:hidden"> What you see may be out of date.</span>
      </IconText>
    </p>
  );
}
