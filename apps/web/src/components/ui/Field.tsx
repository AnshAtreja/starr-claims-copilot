import { type ReactNode, useId } from "react";

export const CONTROL =
  "w-full rounded-control border border-edge bg-sheet px-3 py-2 aria-invalid:border-pencil aria-invalid:outline-pencil";

interface ControlProps {
  id: string;
  className: string;
  "aria-invalid": boolean;
  "aria-describedby": string | undefined;
}

interface Props {
  label: string;
  hint?: string | undefined;
  error?: string | undefined;
  children: (control: ControlProps) => ReactNode;
}

/** A labelled control whose hint and error are read out together with it. */
export function Field({ label, hint, error, children }: Props) {
  const id = useId();
  const about = [hint && `${id}-hint`, error && `${id}-error`].filter(Boolean).join(" ");
  return (
    <div className="grid gap-1">
      <label htmlFor={id} className="font-medium">
        {label}
      </label>
      {children({
        id,
        className: CONTROL,
        "aria-invalid": Boolean(error),
        "aria-describedby": about || undefined,
      })}
      {hint && (
        <p id={`${id}-hint`} className="text-small text-soft">
          {hint}
        </p>
      )}
      {error && (
        <p id={`${id}-error`} className="text-small font-medium text-pencil">
          {error}
        </p>
      )}
    </div>
  );
}
