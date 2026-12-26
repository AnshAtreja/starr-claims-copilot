import type { QueryClient, QueryKey } from "@tanstack/react-query";
import type { ApiError } from "./api";

/** For a change's `onSettled`: looks at the claim or the queue again. Also when the change was
 * refused, because somebody else may have been faster. The button stays busy until the new state is
 * on the screen, but not after an error: the officer reads at once what went wrong. */
export function refetch(client: QueryClient, ...keys: QueryKey[]) {
  return async (_answer: unknown, error: ApiError | null) => {
    const looked = Promise.all(keys.map((queryKey) => client.invalidateQueries({ queryKey })));
    if (!error) await looked;
  };
}
