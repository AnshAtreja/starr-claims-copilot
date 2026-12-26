import { useState } from "react";
import { Loading } from "@/components/Loading";
import { Button } from "@/components/ui/button";
import { PageSkeleton } from "./PageSkeleton";

/** The scan of a page. When it does not come, the paper says so, and it can be asked for again. */
export function Picture({ src, alt }: { src: string; alt: string }) {
  const [tries, setTries] = useState(1);
  const [isMissing, setMissing] = useState(false);
  const [isThere, setThere] = useState(false);
  if (isMissing) {
    return (
      <div className="absolute inset-0 z-10 grid content-start justify-items-center gap-3 px-4 pt-24 text-center text-sm">
        <p role="alert" className="text-ink">
          This page could not be shown.
        </p>
        <Button
          onClick={() => {
            setMissing(false);
            setTries(tries + 1);
          }}
        >
          Try again
        </Button>
      </div>
    );
  }
  return (
    <>
      {!isThere && (
        <Loading what="the page" className="absolute inset-0">
          <PageSkeleton />
        </Loading>
      )}
      <img
        key={tries}
        src={src}
        alt={alt}
        onLoad={() => setThere(true)}
        onError={() => setMissing(true)}
        className="absolute inset-0 size-full"
      />
    </>
  );
}
