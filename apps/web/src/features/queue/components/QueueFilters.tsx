import { SearchIcon } from "lucide-react";
import type { SubmitEvent } from "react";
import { DECISIONS, type Decision } from "@/lib/words";
import { AboutFlags } from "@/components/AboutFlags";
import { Hint } from "@/components/Hint";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect } from "@/components/ui/native-select";
import type { QueueFilter } from "../api/queue";
import { useSearchText } from "../hooks/useSearchText";

interface Props {
  filter: QueueFilter;
  onChange: (next: Partial<QueueFilter>) => void;
}

export function QueueFilters({ filter, onChange }: Props) {
  const box = useSearchText(filter.search, (search) => onChange({ search }));

  function submit(event: SubmitEvent) {
    event.preventDefault();
    box.send();
  }

  return (
    <div className="flex flex-wrap items-center gap-x-5 gap-y-3 max-sm:w-full">
      <form role="search" onSubmit={submit} className="relative max-sm:w-full">
        <Input
          type="search"
          aria-label="Claim id"
          placeholder="Claim id"
          value={box.text}
          onChange={(event) => box.setText(event.target.value)}
          className="pl-8 sm:w-48"
        />
        <SearchIcon
          aria-hidden
          className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground"
        />
      </form>
      <div className="flex items-center gap-2">
        <Label>
          Draft
          <NativeSelect
            value={filter.draft ?? ""}
            onChange={(event) =>
              onChange({ draft: (event.target.value || null) as Decision | null })
            }
          >
            <option value="">Any</option>
            {Object.entries(DECISIONS).map(([decision, name]) => (
              <option key={decision} value={decision}>
                {name}
              </option>
            ))}
          </NativeSelect>
        </Label>
        <Hint about="Draft">
          <p>
            What the copilot proposes, with a dashed outline. Nothing is approved or rejected until
            an officer has decided.
          </p>
          <p>A query was raised where the copilot has a doubt that a person must settle.</p>
        </Hint>
      </div>
      <div className="flex items-center gap-2">
        <Label>
          <Checkbox checked={filter.flagged} onCheckedChange={(flagged) => onChange({ flagged })} />
          Only with flags
        </Label>
        <Hint about="Flags">
          <AboutFlags />
        </Hint>
      </div>
    </div>
  );
}
