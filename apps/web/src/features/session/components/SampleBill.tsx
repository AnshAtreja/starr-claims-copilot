const LINES = [
  ["Room rent", "1,08,000.00"],
  ["Nursing charges", "4,800.00"],
  ["Doctor visit charges", "7,200.00"],
  ["Pharmacy", "11,100.00"],
  ["Diagnostics", "4,800.00"],
  ["Admission kit", "1,200.00"],
];

/** What the workbench does, in one picture: a line on a bill, and what the policy makes of it. */
export function SampleBill() {
  return (
    <div
      aria-hidden
      className="hidden self-end overflow-hidden rounded-t-xl bg-paper px-14 pt-12 pb-16 text-lg text-ink shadow-xl ring-1 ring-foreground/10 lg:block"
    >
      <p className="flex justify-between border-b border-ink pb-2 font-semibold">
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
      <div className="mt-10 border-l-4 border-ink pl-5">
        <p className="text-2xl font-semibold">₹60,000 of ₹1,08,000 is payable</p>
        <p className="text-ink/70">
          ₹18,000 a day is above the limit of ₹10,000 a day, so the policy pays ₹10,000 for each of
          the 6 days.
        </p>
        <p className="mt-3 font-paper text-base">
          “Room rent is payable up to 1% of the sum insured per day for a normal room”
        </p>
        <p className="text-ink/70">Clause 4.1</p>
      </div>
    </div>
  );
}
