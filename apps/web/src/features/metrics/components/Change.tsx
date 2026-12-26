import { EqualIcon, TrendingDownIcon, TrendingUpIcon } from "lucide-react";
import { IconText } from "@/components/IconText";
import { KINDS } from "../kinds";
import { period } from "../period";

interface Props {
  kind: keyof typeof KINDS;
  now: number | null;
  before: number | null;
  days: number;
}

/** How a number compares with the period before: green where it got better, amber where it did not. */
export function Change({ kind, now, before, days }: Props) {
  if (now === null || before === null) return null;
  const { show, better, ...words } = KINDS[kind];
  if (show(now) === show(before)) {
    return (
      <IconText icon={EqualIcon} colour="text-muted-foreground">
        The same as in the {period(days)} before
      </IconText>
    );
  }
  const went = now < before ? "less" : "more";
  return (
    <IconText
      icon={went === "less" ? TrendingDownIcon : TrendingUpIcon}
      colour={went === better ? "text-green" : "text-amber"}
    >
      {words[went]} than in the {period(days)} before ({show(before)})
    </IconText>
  );
}
