import { Bar } from "./Bar";

interface Props {
  rows: { name: string; count: number }[];
  empty?: string;
}

/** Named counts, with bars that compare them. */
export function Tally({ rows, empty }: Props) {
  if (rows.length === 0) return <p className="text-soft">{empty}</p>;
  const most = Math.max(1, ...rows.map(({ count }) => count));
  return (
    <dl className="grid gap-y-2.5 sm:grid-cols-[18rem_1fr]">
      {rows.map(({ name, count }) => (
        <div key={name} className="contents">
          <dt>{name}</dt>
          <dd className="grid grid-cols-[1fr_2.5rem] items-center gap-3">
            <Bar value={count} of={most} />
            <span className="money col-start-2 font-medium">{count}</span>
          </dd>
        </div>
      ))}
    </dl>
  );
}
