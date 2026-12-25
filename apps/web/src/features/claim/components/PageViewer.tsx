import { CopyIcon, type LucideIcon, ZoomInIcon, ZoomOutIcon } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { IconText } from "@/components/IconText";
import { useSpotlight } from "../hooks/spotlight";
import type { DraftedClaim } from "../types";
import { PageImage } from "./PageImage";
import { PageInEnglish } from "./PageInEnglish";
import { PageTabs } from "./PageTabs";

const ZOOMS = [1, 1.5, 2, 3];

/** The claim's papers, one at a time, turned to whatever value the officer asks about. */
export function PageViewer({ claim }: { claim: DraftedClaim }) {
  const { pageId, spot, turnTo } = useSpotlight();
  const [zoom, setZoom] = useState(1);
  const frame = useRef<HTMLDivElement>(null);
  const mark = useRef<HTMLDivElement>(null);
  const page = claim.pages.find(({ id }) => id === pageId);

  useEffect(() => {
    if (frame.current && mark.current) centre(frame.current, mark.current);
  }, [spot, pageId, zoom]);

  if (!page) return <p className="p-6">This claim has no pages.</p>;
  return (
    <section aria-label="Papers" className="flex h-full flex-col">
      <div className="flex items-center justify-between gap-3 px-4 py-3">
        <PageTabs pages={claim.pages} current={page.id} onTurn={turnTo} />
        <div role="group" aria-label="Zoom" className="flex">
          <ZoomButton
            name="Zoom out"
            icon={ZoomOutIcon}
            to={ZOOMS.findLast((z) => z < zoom)}
            onZoom={setZoom}
          />
          <ZoomButton
            name="Zoom in"
            icon={ZoomInIcon}
            to={ZOOMS.find((z) => z > zoom)}
            onZoom={setZoom}
          />
        </div>
      </div>
      <div
        ref={frame}
        className="relative min-h-0 grow overflow-auto border-t bg-secondary p-3 sm:p-5"
      >
        <PageImage claim={claim} page={page} zoom={zoom} mark={mark} />
      </div>
      <PageInEnglish page={page} />
      {page.copy_of && (
        <p className="border-t px-4 py-3">
          <IconText icon={CopyIcon} colour="text-amber">
            This is a second copy of another page, so its amounts are not counted.
          </IconText>
        </p>
      )}
    </section>
  );
}

interface ZoomButtonProps {
  name: string;
  icon: LucideIcon;
  to: number | undefined;
  onZoom: (zoom: number) => void;
}

function ZoomButton({ name, icon: Icon, to, onZoom }: ZoomButtonProps) {
  return (
    <Button
      variant="ghost"
      size="icon-sm"
      aria-label={name}
      disabled={!to}
      onClick={() => to && onZoom(to)}
    >
      <Icon />
    </Button>
  );
}

/** Scrolls the frame, and only the frame, until the mark is in its middle. Of a mark that is wider
 * than the frame, the end shows: on a bill that is where the amount is. The offsets are measured from
 * the paper and from the frame, which are `relative` for that. */
function centre(frame: HTMLElement, mark: HTMLElement) {
  const paper = mark.offsetParent as HTMLElement | null;
  const over = mark.offsetWidth - frame.clientWidth;
  frame.scrollTo({
    top: (paper?.offsetTop ?? 0) + mark.offsetTop + (mark.offsetHeight - frame.clientHeight) / 2,
    left: (paper?.offsetLeft ?? 0) + mark.offsetLeft + (over > 0 ? over + 16 : over / 2),
    behavior: "smooth",
  });
}
