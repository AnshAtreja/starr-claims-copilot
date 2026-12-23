import { createContext, type ReactNode, useContext, useMemo, useState } from "react";
import type { Spot } from "../types";

/** The highlighter: which page lies on the desk, and which value is marked on it. */
interface Spotlight {
  pageId: string | null;
  spot: Spot | null;
  glance: Spot | null; // under the pointer, not chosen
  show: (spot: Spot) => void; // turns to the value's page and marks it
  turnTo: (pageId: string) => void;
  glanceAt: (spot: Spot | null) => void;
}

const SpotlightContext = createContext<Spotlight | null>(null);

export function SpotlightProvider({
  firstPage,
  children,
}: {
  firstPage: string | null;
  children: ReactNode;
}) {
  const [pageId, turnTo] = useState(firstPage);
  const [spot, setSpot] = useState<Spot | null>(null);
  const [glance, glanceAt] = useState<Spot | null>(null);
  const value = useMemo(() => {
    const show = (next: Spot) => {
      setSpot(next);
      turnTo(next.source.page_id);
    };
    return { pageId, spot, glance, show, turnTo, glanceAt };
  }, [pageId, spot, glance]);
  return <SpotlightContext value={value}>{children}</SpotlightContext>;
}

export function useSpotlight(): Spotlight {
  const spotlight = useContext(SpotlightContext);
  if (!spotlight) throw new Error("useSpotlight needs a SpotlightProvider around it");
  return spotlight;
}
