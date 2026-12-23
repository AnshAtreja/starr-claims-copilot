import { Loading } from "@/components/ui/Loading";
import { Notice } from "@/components/ui/Notice";
import { useQueue, type View } from "../api/queue";
import { useQueueFilter } from "../hooks/useQueueFilter";
import { EmptyQueue } from "./EmptyQueue";
import { Pager } from "./Pager";
import { QueueFilters } from "./QueueFilters";
import { QueueTable } from "./QueueTable";

const VIEWS: { view: View; name: string }[] = [
  { view: "open", name: "To decide" },
  { view: "processing", name: "Being read" },
  { view: "decided", name: "Decided" },
];

export function QueuePage() {
  const { filter, change, isNarrowed } = useQueueFilter();
  const queue = useQueue(filter);
  return (
    <div className="px-4 pb-10 sm:px-6">
      <title>Queue, Starr Health claims</title>
      <h1 className="sr-only">Queue</h1>
      <div className="flex flex-wrap items-end justify-between gap-x-8 gap-y-3 pt-4">
        <div role="group" aria-label="Which claims" className="flex gap-1">
          {VIEWS.map(({ view, name }) => (
            <button
              key={view}
              type="button"
              aria-pressed={filter.view === view}
              onClick={() => change({ view })}
              className="rounded-t-control px-5 py-2.5 font-medium text-soft hover:text-ink aria-pressed:bg-sheet aria-pressed:text-ink"
            >
              {name}{" "}
              <span className="money ml-1 font-normal">{queue.data?.counts[view] ?? ""}</span>
            </button>
          ))}
        </div>
        <div className="pb-3">
          <QueueFilters filter={filter} onChange={change} />
        </div>
      </div>
      <div className="rounded-paper bg-sheet pb-2" aria-busy={queue.isPlaceholderData}>
        {queue.isError && <Notice tone="problem">{queue.error.message}</Notice>}
        {queue.isPending && <Loading what="the queue" />}
        {queue.data?.items.length === 0 && (
          <EmptyQueue
            view={filter.view}
            isNarrowed={isNarrowed}
            onWiden={() => change({ search: "", draft: null, flagged: false })}
          />
        )}
        {queue.data && queue.data.items.length > 0 && (
          <>
            <QueueTable view={filter.view} items={queue.data.items} />
            <Pager
              page={filter.page}
              pageSize={queue.data.page_size}
              total={queue.data.total}
              onTurn={(page) => change({ page })}
            />
          </>
        )}
      </div>
    </div>
  );
}
