import { Loading } from "@/components/Loading";
import { Notice } from "@/components/Notice";
import { Segmented } from "@/components/Segmented";
import { Card } from "@/components/ui/card";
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
  const views = VIEWS.map(({ view, name }) => ({
    value: view,
    name: (
      <>
        {name} <span className="money font-normal">{queue.data?.counts[view] ?? ""}</span>
      </>
    ),
  }));
  return (
    <div className="mx-auto grid max-w-[90rem] grid-cols-1 gap-4 p-4 sm:p-6">
      <title>Queue, Starr Health claims</title>
      <h1 className="sr-only">Queue</h1>
      <div className="flex flex-wrap items-center justify-between gap-x-8 gap-y-3">
        <Segmented
          label="Which claims"
          value={filter.view}
          options={views}
          onChange={(view) => change({ view })}
        />
        <QueueFilters filter={filter} onChange={change} />
      </div>
      {queue.isError && <Notice tone="problem">{queue.error.message}</Notice>}
      {queue.isPending && <Loading what="the queue" />}
      {queue.data && (
        <Card className="gap-0 py-0" aria-busy={queue.isPlaceholderData}>
          {queue.data.items.length === 0 ? (
            <EmptyQueue
              view={filter.view}
              isNarrowed={isNarrowed}
              onWiden={() => change({ search: "", draft: null, flagged: false })}
            />
          ) : (
            <QueueTable view={filter.view} items={queue.data.items} />
          )}
          <Pager
            page={filter.page}
            pageSize={queue.data.page_size}
            total={queue.data.total}
            onTurn={(page) => change({ page })}
          />
        </Card>
      )}
    </div>
  );
}
