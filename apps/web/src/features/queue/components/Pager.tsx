import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { NativeSelect } from "@/components/ui/native-select";
import { PAGE_SIZES } from "../hooks/usePageSize";

interface Props {
  page: number;
  pageSize: number;
  total: number;
  onTurn: (page: number) => void;
  onResize: (pageSize: number, page: number) => void;
}

/** From page to page, and how long a page is. A list that fits on the shortest page has neither. */
export function Pager({ page, pageSize, total, onTurn, onResize }: Props) {
  if (total <= PAGE_SIZES[0]) return null;
  const before = (page - 1) * pageSize;
  const last = Math.min(before + pageSize, total);

  /** The claim at the top of this page is on the next one, too. */
  function resize(next: number) {
    onResize(next, Math.floor(before / next) + 1);
  }

  return (
    <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 border-t px-4 py-3 columns:px-6">
      <Label>
        Claims per page
        <NativeSelect value={pageSize} onChange={(event) => resize(Number(event.target.value))}>
          {PAGE_SIZES.map((size) => (
            <option key={size} value={size}>
              {size}
            </option>
          ))}
        </NativeSelect>
      </Label>
      <div className="flex items-center gap-4">
        <p className="money">
          {before + 1} to {last} of {total}
        </p>
        <div className="flex gap-2">
          <Button variant="outline" disabled={page === 1} onClick={() => onTurn(page - 1)}>
            Previous
          </Button>
          <Button variant="outline" disabled={last >= total} onClick={() => onTurn(page + 1)}>
            Next
          </Button>
        </div>
      </div>
    </div>
  );
}
