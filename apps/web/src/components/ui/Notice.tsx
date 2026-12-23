import type { ReactNode } from "react";

const TONES = {
  problem: "border-pencil bg-pencil-faint",
  done: "border-sign bg-sign-faint",
};

/** Something the officer must know now. Screen readers announce it when it appears. */
export function Notice({ tone, children }: { tone: keyof typeof TONES; children: ReactNode }) {
  return (
    <div
      role={tone === "problem" ? "alert" : "status"}
      className={`border-l-4 px-4 py-3 ${TONES[tone]}`}
    >
      {children}
    </div>
  );
}
