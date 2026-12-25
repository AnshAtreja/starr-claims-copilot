import { SearchIcon } from "lucide-react";
import { type SubmitEvent, useState } from "react";
import { DECISIONS, type Decision } from "@/lib/words";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect } from "@/components/ui/native-select";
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
    <div className="flex flex-wrap items-center gap-x-5 gap-y-3">
      <form role="search" onSubmit={submit} className="flex gap-2 max-sm:w-full">
        <span className="relative max-sm:grow">
          <Input
            type="search"
            aria-label="Claim id"
            placeholder="Claim id"
            value={search}
            onChange={(event) => {
              setSearch(event.target.value);
              if (!event.target.value) onChange({ search: "" });
            }}
            className="pl-8 sm:w-40"
          />
          <SearchIcon
            aria-hidden
            className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground"
          />
        </span>
        <Button variant="outline" type="submit">
          Find
        </Button>
      </form>
      <Label>
        Draft
        <NativeSelect
          value={filter.draft ?? ""}
          onChange={(event) => onChange({ draft: (event.target.value || null) as Decision | null })}
        >
          <option value="">Any</option>
          {Object.entries(DECISIONS).map(([decision, name]) => (
            <option key={decision} value={decision}>
              {name}
            </option>
          ))}
        </NativeSelect>
      </Label>
      <Label>
        <Checkbox checked={filter.flagged} onCheckedChange={(flagged) => onChange({ flagged })} />
        Only with flags
      </Label>
    </div>
  );
}
