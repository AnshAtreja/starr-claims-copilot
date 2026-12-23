import { Button } from "@/components/ui/button";

interface Props {
  page: number;
  pageSize: number;
  total: number;
  onTurn: (page: number) => void;
}

export function Pager({ page, pageSize, total, onTurn }: Props) {
  if (total <= pageSize) return null;
  const last = Math.min(page * pageSize, total);
  return (
    <div className="flex items-center gap-4 border-t px-6 py-3">
      <Button variant="outline" disabled={page === 1} onClick={() => onTurn(page - 1)}>
        Previous
      </Button>
      <p className="money">
        {(page - 1) * pageSize + 1} to {last} of {total}
      </p>
      <Button variant="outline" disabled={last === total} onClick={() => onTurn(page + 1)}>
        Next
      </Button>
    </div>
  );
}
