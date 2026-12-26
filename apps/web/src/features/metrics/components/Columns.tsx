import { count } from "@/lib/format";

interface Props {
  name: string;
  values: number[];
  most: number; // the value of a full column, the same for every row of columns
}

/** One row of the chart. The highest column carries its number, which gives the others their size. */
export function Columns({ name, values, most }: Props) {
  const highest = values.lastIndexOf(Math.max(...values));
  return (
    <div className="pointer-events-none relative pt-3">
      <p className="text-muted-foreground">{name}</p>
      <div className="flex h-24 border-b pt-6">
        {values.map((value, index) => (
          <span key={index} className="flex min-w-0 flex-1 flex-col items-center justify-end">
            {index === highest && value > 0 && <span className="money">{count(value)}</span>}
            {value > 0 && (
              <span
                className="min-h-0.5 w-[calc(100%-2px)] max-w-6 shrink-0 rounded-t-[4px] bg-primary"
                style={{ height: `${(value / most) * 100}%` }}
              />
            )}
          </span>
        ))}
      </div>
    </div>
  );
}
