import { sentence } from "@/lib/format";
import { type Flag, FLAGS } from "@/lib/words";
import type { FraudSignal } from "../types";
import { Section } from "./Section";
import { SourceLink } from "./SourceLink";

interface Props {
  signals: FraudSignal[];
  checked: readonly Flag[];
  onCheck: ((flag: Flag, checked: boolean) => void) | null; // null: there is nothing to decide now
  isRefused: boolean; // the decision was, because a flag was not checked
}

/** Each doubt with what it rests on. A person has to look at every one before deciding. */
export function FlagsPanel({ signals, checked, onCheck, isRefused }: Props) {
  const flags = [...new Set(signals.map(({ code }) => code))];
  if (flags.length === 0) return null;
  return (
    <Section title={flags.length === 1 ? "One thing looks wrong" : "Some things look wrong"}>
      {flags.map((flag) => (
        <div key={flag} className="grid gap-3 border-l-4 border-pencil pl-4">
          <h3 className="font-semibold text-pencil">{FLAGS[flag]}</h3>
          {signals.map(
            (signal, index) =>
              signal.code === flag && <Signal key={index} id={`flag-${index}`} signal={signal} />,
          )}
          {onCheck && (
            <label className="inline-flex items-center gap-2 justify-self-start font-medium">
              <input
                type="checkbox"
                checked={checked.includes(flag)}
                aria-invalid={isRefused && !checked.includes(flag)}
                onChange={(event) => onCheck(flag, event.target.checked)}
                className="size-4 accent-sign aria-invalid:outline-2 aria-invalid:outline-offset-2 aria-invalid:outline-pencil"
              />
              I have checked this
            </label>
          )}
        </div>
      ))}
    </Section>
  );
}

function Signal({ id, signal }: { id: string; signal: FraudSignal }) {
  return (
    <div>
      <p>{sentence(signal.reason)}</p>
      <dl className="mt-1 grid gap-y-1 sm:grid-cols-[16rem_1fr]">
        {signal.evidence.map(({ label, value, source }, index) => (
          <div key={index} className="contents">
            <dt className="text-soft">{sentence(label)}</dt>
            <dd>
              <SourceLink id={`${id}-${index}`} label={label} source={source}>
                {sentence(value)}
              </SourceLink>
            </dd>
          </div>
        ))}
      </dl>
    </div>
  );
}
