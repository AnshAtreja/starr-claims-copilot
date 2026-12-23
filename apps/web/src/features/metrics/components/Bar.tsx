interface Props {
  value: number;
  of: number; // the value of a full bar
  colour?: string;
}

/** A length beside a number that is always written out, so it says nothing to a screen reader. */
export function Bar({ value, of, colour = "bg-primary" }: Props) {
  if (value <= 0) return null;
  const share = Math.min(1, value / of);
  return (
    <span
      aria-hidden
      className={`block h-3 min-w-0.5 rounded-r-[4px] ${colour}`}
      style={{ width: `${share * 100}%` }}
    />
  );
}
