import { BedIcon, SunIcon } from "lucide-react";
import { IconText } from "@/components/IconText";
import { CLAIM_TYPES, type ClaimKind } from "@/lib/words";

/** A bed for the night, or home the same day. */
const LOOKS = {
  inpatient: { icon: BedIcon, colour: "text-blue" },
  daycare: { icon: SunIcon, colour: "text-amber" },
};

export function ClaimType({ type }: { type: ClaimKind }) {
  return <IconText {...LOOKS[type]}>{CLAIM_TYPES[type]}</IconText>;
}
