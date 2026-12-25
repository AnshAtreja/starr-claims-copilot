import { ClauseText } from "@/components/ClauseText";
import { DecisionBadge } from "@/components/DecisionBadge";
import { Card } from "@/components/ui/card";

const LINES = [
  ["Room rent, 6 days", "1,08,000.00"],
  ["Nursing charges", "4,800.00"],
  ["Doctor visit charges", "7,200.00"],
  ["Pharmacy", "11,100.00"],
  ["Diagnostics", "4,800.00"],
];
const CLAUSE = "Room rent is payable up to 1% of the sum insured per day for a normal room";

/** What the workbench does, in one picture: a line on a bill, and what the policy makes of it. */
export function SampleBill() {
  return (
    <div
      aria-hidden
      className="m-3 hidden place-items-center rounded-xl bg-secondary p-8 lg:grid lg:ml-0"
    >
      <div className="w-full max-w-lg">
        <div className="mr-12 rounded-lg bg-paper px-8 pt-7 pb-16 text-ink shadow-md">
          <p className="text-lg font-semibold">Lakeside General Hospital</p>
          <p>Final bill</p>
          <p className="mt-6 flex justify-between border-b border-ink pb-1.5 font-semibold">
            Particulars <span>Amount (Rs)</span>
          </p>
          <ul>
            {LINES.map(([name, amount], index) => (
              <li key={name} className="relative flex justify-between py-1.5">
                {index === 0 && (
                  <span className="absolute -inset-x-3 inset-y-0.5 origin-left animate-mark rounded-[3px_8px_4px_9px] bg-mark mix-blend-multiply [animation-delay:500ms] [animation-duration:500ms] [animation-fill-mode:backwards]" />
                )}
                {name} <span className="money">{amount}</span>
              </li>
            ))}
          </ul>
        </div>
        <Card className="relative -mt-10 ml-12 gap-3 px-(--card-spacing) shadow-lg">
          <DecisionBadge decision="partial" />
          <div>
            <p className="text-xl font-semibold">₹60,000 of ₹1,08,000 is payable</p>
            <p className="text-muted-foreground">
              The room cost ₹18,000 a day. The policy pays up to ₹10,000.
            </p>
          </div>
          <ClauseText id="4.1" text={CLAUSE} quote="1% of the sum insured per day" />
        </Card>
      </div>
    </div>
  );
}
