import { type RefObject, useMemo } from "react";
import { pageName } from "@/lib/words";
import { spotsOf } from "../fields";
import { useSpotlight } from "../hooks/spotlight";
import type { DraftedClaim, Page, Source, Spot } from "../types";
import { Picture } from "./Picture";

interface Props {
  claim: DraftedClaim;
  page: Page;
  zoom: number;
  mark: RefObject<HTMLDivElement | null>;
  onFind: () => void;
}

/** A page with the highlighter on it. The places other values were read from can be chosen too,
 * which leads to the value; by keyboard, the values themselves lead to their places. */
export function PageImage({ claim, page, zoom, mark, onFind }: Props) {
  const { spot, glance, show, glanceAt } = useSpotlight();
  const spots = useMemo(
    () => spotsOf(claim).filter((s) => s.source.page_id === page.id),
    [claim, page.id],
  );
  const chosen = spot?.source.page_id === page.id ? spot : null;
  const glanced = glance?.source.page_id === page.id && glance.key !== chosen?.key ? glance : null;

  function choose(next: Spot) {
    show(next);
    onFind();
    document.getElementById(next.key)?.scrollIntoView({ block: "center", behavior: "smooth" });
  }

  return (
    <div
      className="relative mx-auto bg-paper shadow-md"
      style={{ width: `${zoom * 100}%`, aspectRatio: `${page.width} / ${page.height}` }}
    >
      <Picture
        key={page.id}
        src={`/api/claims/${claim.id}/pages/${page.id}/image`}
        alt={`${pageName(page.doc_type)}, page ${page.number} of ${page.file}`}
      />
      {glanced?.source.box && (
        <div
          style={place(glanced.source.box, page)}
          className="absolute bg-mark/50 mix-blend-multiply"
        />
      )}
      {chosen?.source.box && (
        <div
          key={chosen.key}
          ref={mark}
          data-testid="mark"
          style={place(chosen.source.box, page)}
          className="absolute origin-left animate-mark rounded-[3px_8px_4px_9px] bg-mark mix-blend-multiply"
        />
      )}
      {spots.map((s) => (
        <button
          key={s.key}
          type="button"
          tabIndex={-1}
          aria-hidden
          title={s.label}
          style={s.source.box ? place(s.source.box, page) : undefined}
          onClick={() => choose(s)}
          onPointerEnter={() => glanceAt(s)}
          onPointerLeave={() => glanceAt(null)}
          className="absolute"
        />
      ))}
    </div>
  );
}

const MARGIN = 6; // a highlighter is a little wider than the line it marks

function place(box: NonNullable<Source["box"]>, page: Page) {
  const { x0, y0, x1, y1 } = box;
  const share = (length: number, of: number) => `${(length / of) * 100}%`;
  return {
    left: share(x0 - MARGIN, page.width),
    top: share(y0 - MARGIN, page.height),
    width: share(x1 - x0 + 2 * MARGIN, page.width),
    height: share(y1 - y0 + 2 * MARGIN, page.height),
  };
}
