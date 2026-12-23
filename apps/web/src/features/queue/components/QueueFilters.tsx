import { type SubmitEvent, useState } from "react";
import { DECISIONS, type Decision } from "@/lib/words";
import { Button } from "@/components/ui/Button";
import { CONTROL } from "@/components/ui/Field";
import { Select } from "@/components/ui/Select";
import type { QueueFilter } from "../api/queue";

interface Props {
  filter: QueueFilter;
  onChange: (next: Partial<QueueFilter>) => void;
}

export function QueueFilters({ filter, onChange }: Props) {
  const [search, setSearch] = useState(filter.search);

  function submit(event: SubmitEvent) {
    event.preventDefault();
    onChange({ search: search.trim() });
  }

  return (
    <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
      <form role="search" onSubmit={submit} className="flex gap-2">
        <input
          type="search"
          aria-label="Claim id"
          placeholder="Claim id"
          value={search}
          onChange={(event) => {
            setSearch(event.target.value);
            if (!event.target.value) onChange({ search: "" });
          }}
          className={`${CONTROL} max-w-40`}
        />
        <Button type="submit">Find</Button>
      </form>
      <label className="flex items-center gap-2">
        Draft
        <Select
          value={filter.draft ?? ""}
          onChange={(event) => onChange({ draft: (event.target.value || null) as Decision | null })}
          className={CONTROL}
        >
          <option value="">Any</option>
          {Object.entries(DECISIONS).map(([decision, name]) => (
            <option key={decision} value={decision}>
              {name}
            </option>
          ))}
        </Select>
      </label>
      <label className="flex items-center gap-2">
        <input
          type="checkbox"
          checked={filter.flagged}
          onChange={(event) => onChange({ flagged: event.target.checked })}
          className="size-4 accent-ink"
        />
        Only with flags
      </label>
    </div>
  );
}
