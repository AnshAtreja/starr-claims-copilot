/** Names what is on its way, so that a slow answer is not a blank page. */
export function Loading({ what }: { what: string }) {
  return (
    <p role="status" className="p-8 text-soft">
      Loading {what}
    </p>
  );
}
