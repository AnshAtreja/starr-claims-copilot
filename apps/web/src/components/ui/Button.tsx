import type { ButtonHTMLAttributes } from "react";

const LOOKS = {
  primary: "bg-sign px-4 py-2 font-semibold text-sheet hover:bg-sign-deep",
  plain: "border border-edge bg-sheet px-4 py-2 font-medium hover:bg-shade",
  quiet: "font-medium underline decoration-edge underline-offset-4 hover:decoration-ink",
};

interface Props extends ButtonHTMLAttributes<HTMLButtonElement> {
  look?: keyof typeof LOOKS;
  busy?: boolean;
}

export function Button({ look = "plain", busy = false, className = "", ...rest }: Props) {
  return (
    <button
      type="button"
      {...rest}
      disabled={busy || rest.disabled}
      aria-busy={busy}
      className={`rounded-control disabled:opacity-60 ${LOOKS[look]} ${className}`}
    />
  );
}
