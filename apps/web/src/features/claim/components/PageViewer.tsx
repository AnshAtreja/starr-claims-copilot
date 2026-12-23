import { useEffect, useRef, useState } from "react";
import { useSpotlight } from "../hooks/spotlight";
import type { DraftedClaim } from "../types";
import { PageImage } from "./PageImage";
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
      <PageTabs pages={claim.pages} current={page.id} onTurn={turnTo} />
      <div className="relative min-h-0 grow">
        <div ref={frame} className="absolute inset-0 overflow-auto bg-baize p-3 sm:p-5">
          <PageImage claim={claim} page={page} zoom={zoom} mark={mark} />
        </div>
        <div role="group" aria-label="Zoom" className="absolute right-6 bottom-4 flex gap-px">
          <ZoomButton name="Zoom out" to={ZOOMS.findLast((z) => z < zoom)} onZoom={setZoom}>
            −
          </ZoomButton>
          <ZoomButton name="Zoom in" to={ZOOMS.find((z) => z > zoom)} onZoom={setZoom}>
            +
          </ZoomButton>
        </div>
      </div>
      {page.copy_of && (
        <p className="bg-baize px-5 pb-3 font-medium">
          This is a second copy of another page, so its amounts are not counted.
        </p>
      )}
    </section>
  );
}

interface ZoomButtonProps {
  name: string;
  to: number | undefined;
  onZoom: (zoom: number) => void;
  children: string;
}

function ZoomButton({ name, to, onZoom, children }: ZoomButtonProps) {
  return (
    <button
      type="button"
      aria-label={name}
      disabled={!to}
      onClick={() => to && onZoom(to)}
      className="size-10 bg-ink text-lead text-sheet first:rounded-l-control last:rounded-r-control disabled:text-sheet/50"
    >
      {children}
    </button>
  );
}

/** Scrolls the frame, and only the frame, until the mark is in its middle. Of a mark that is wider
 * than the frame, the end shows: on a bill that is where the amount is. */
function centre(frame: HTMLElement, mark: HTMLElement) {
  const paper = mark.offsetParent as HTMLElement | null;
  const over = mark.offsetWidth - frame.clientWidth;
  frame.scrollTo({
    top: (paper?.offsetTop ?? 0) + mark.offsetTop + (mark.offsetHeight - frame.clientHeight) / 2,
    left: (paper?.offsetLeft ?? 0) + mark.offsetLeft + (over > 0 ? over + 16 : over / 2),
    behavior: "smooth",
  });
}
