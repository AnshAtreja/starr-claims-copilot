import { TriangleAlertIcon } from "lucide-react";
import { AboutFlags } from "@/components/AboutFlags";
import { Hint } from "@/components/Hint";
import { Section } from "@/components/Section";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import { sentence } from "@/lib/format";
import { type Flag, FLAG_MEANINGS, FLAGS } from "@/lib/words";
import type { FraudSignal } from "../types";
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
    <Section
      title={flags.length === 1 ? "One thing looks wrong" : "Some things look wrong"}
      icon={TriangleAlertIcon}
      colour="text-amber"
      hint={<AboutFlags />}
    >
      {flags.map((flag) => (
        <div key={flag} className="grid gap-3 rounded-lg border p-4">
          <div className="flex items-center gap-2">
            <h3 className="font-semibold">{FLAGS[flag]}</h3>
            <Hint about={FLAGS[flag]}>
              <p>{FLAG_MEANINGS[flag]}</p>
            </Hint>
          </div>
          {signals.map(
            (signal, index) =>
              signal.code === flag && <Signal key={index} id={`flag-${index}`} signal={signal} />,
          )}
          {onCheck && (
            <div className="flex items-center gap-2">
              <Label>
                <Checkbox
                  checked={checked.includes(flag)}
                  aria-invalid={isRefused && !checked.includes(flag)}
                  onCheckedChange={(isChecked) => onCheck(flag, isChecked)}
                />
                I have checked this
              </Label>
              <Hint about="I have checked this">
                <p>
                  Tick it once you have compared the papers yourself. Without the tick nothing can
                  be decided, and the tick is kept in the history with your name.
                </p>
              </Hint>
            </div>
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
      <dl className="mt-1 grid gap-x-4 gap-y-1 sm:grid-cols-[14rem_1fr]">
        {signal.evidence.map(({ label, value, source }, index) => (
          <div key={index} className="contents">
            <dt className="text-muted-foreground">{sentence(label)}</dt>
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
