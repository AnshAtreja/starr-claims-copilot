import { LanguagesIcon } from "lucide-react";
import { IconText } from "@/components/IconText";
import { InHindi } from "@/components/InHindi";
import {
  Collapsible,
  CollapsibleChevron,
  CollapsiblePanel,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import type { Page } from "../types";
import { SourceLink } from "./SourceLink";

/** A page in Hindi, line by line. Choosing a line marks it on the paper. */
export function PageInEnglish({ page }: { page: Page }) {
  if (page.lines.length === 0) return null;
  return (
    <Collapsible className="border-t">
      <CollapsibleTrigger className="flex w-full items-center justify-between px-4 py-3 hover:bg-accent">
        <IconText icon={LanguagesIcon} colour="text-violet">
          This page in English
        </IconText>
        <CollapsibleChevron className="opacity-60" />
      </CollapsibleTrigger>
      <CollapsiblePanel hiddenUntilFound>
        <ul className="grid max-h-64 gap-2 overflow-auto px-4 pb-4">
          {page.lines.map(({ english, written, source }, index) => (
            <li key={index}>
              <SourceLink id={`english-${page.id}-${index}`} label={english} source={source}>
                {english}
              </SourceLink>
              <InHindi>{written}</InHindi>
            </li>
          ))}
        </ul>
      </CollapsiblePanel>
    </Collapsible>
  );
}
