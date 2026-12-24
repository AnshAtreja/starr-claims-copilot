import { useEffect, useRef } from "react";
import { Segmented } from "@/components/Segmented";
import { nameOf } from "../pages";
import type { Page } from "../types";

interface Props {
  pages: Page[];
  current: string;
  onTurn: (pageId: string) => void;
}

/** The dividers of the claim's file. */
export function PageTabs({ pages, current, onTurn }: Props) {
  const file = useRef<HTMLDivElement>(null);
  const options = pages.map((page) => ({ value: page.id, name: nameOf(page, pages) }));

  useEffect(() => {
    const tab = file.current?.querySelector("[aria-pressed=true]");
    tab?.scrollIntoView({ block: "nearest", inline: "center" });
  }, [current]);

  return (
    <div ref={file} className="shrink-0 px-4 py-3">
      <Segmented label="Pages" value={current} options={options} onChange={onTurn} />
    </div>
  );
}
