import { useSearchParams } from "react-router";
import { DECISIONS, type Decision } from "@/lib/words";
import type { QueueFilter } from "../api/queue";
import { VIEWS } from "../views";

/** What the queue shows at an address. */
export function readFilter(params: URLSearchParams): QueueFilter {
  const draft = params.get("draft") ?? "";
  return {
    view: VIEWS.find((view) => view === params.get("view")) ?? "open",
    search: params.get("search") ?? "",
    draft: draft in DECISIONS ? (draft as Decision) : null,
    flagged: params.has("flagged"),
    page: Math.max(1, Number(params.get("page")) || 1),
  };
}

/** What the queue shows is in the address, so going back from a claim finds it as it was. */
export function useQueueFilter() {
  const [params, setParams] = useSearchParams();
  const filter = readFilter(params);

  /** Any other change starts again at the first page. */
  function change(next: Partial<QueueFilter>) {
    const { view, search, draft, flagged, page } = { ...filter, page: 1, ...next };
    const kept = new URLSearchParams();
    if (view !== "open") kept.set("view", view);
    if (search) kept.set("search", search);
    if (draft) kept.set("draft", draft);
    if (flagged) kept.set("flagged", "");
    if (page > 1) kept.set("page", String(page));
    // The next page starts at its top. Whoever types or chooses stays where the controls are.
    setParams(kept, { replace: true, preventScrollReset: !("page" in next) });
  }

  return { filter, change, isNarrowed: Boolean(filter.search || filter.draft || filter.flagged) };
}
