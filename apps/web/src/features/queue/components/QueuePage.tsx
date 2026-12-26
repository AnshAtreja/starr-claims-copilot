import { CouldNotLoad } from "@/components/CouldNotLoad";
import { Loading } from "@/components/Loading";
import { Segmented } from "@/components/Segmented";
import { Card } from "@/components/ui/card";
import { useQueue } from "../api/queue";
import { usePageSize } from "../hooks/usePageSize";
import { useQueueFilter } from "../hooks/useQueueFilter";
import { VIEW_NAMES, VIEWS } from "../views";
import { EmptyQueue } from "./EmptyQueue";
import { Pager } from "./Pager";
import { QueueFilters } from "./QueueFilters";
import { QueueSkeleton } from "./QueueSkeleton";
import { QueueTable } from "./QueueTable";

export function QueuePage() {
  const { filter, change, isNarrowed } = useQueueFilter();
  const [pageSize, setPageSize] = usePageSize();
  const queue = useQueue(filter, pageSize);
  // Until the next list is there the last one stays, but never under the columns of another view.
  const list = queue.data?.view === filter.view ? queue.data : undefined;
  const counts = queue.data?.counts;
  // Deleting is rare: without deleted claims there is no such list to choose.
  const shown = VIEWS.filter(
    (view) => view !== "deleted" || view === filter.view || counts?.deleted,
  );
  const views = shown.map((view) => ({
    value: view,
    name: (
      <>
        {VIEW_NAMES[view]} <span className="money font-normal">{counts?.[view] ?? ""}</span>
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
      {queue.isError && (
        <CouldNotLoad
          what="The queue"
          why={queue.error.message}
          isTrying={queue.isFetching}
          onRetry={queue.refetch}
        />
      )}
      {!list && !queue.isError && (
        <Loading what="the queue">
          <QueueSkeleton rows={10} />
        </Loading>
      )}
      {list && (
        <Card className="gap-0 py-0" aria-busy={queue.isPlaceholderData}>
          {list.items.length === 0 ? (
            <EmptyQueue
              view={filter.view}
              isNarrowed={isNarrowed}
              onWiden={() => change({ search: "", draft: null, flagged: false })}
            />
          ) : (
            <QueueTable view={filter.view} items={list.items} />
          )}
          <Pager
            page={filter.page}
            pageSize={pageSize}
            total={list.total}
            onTurn={(page) => change({ page })}
            onResize={(size, page) => {
              setPageSize(size);
              change({ page });
            }}
          />
        </Card>
      )}
    </div>
  );
}
