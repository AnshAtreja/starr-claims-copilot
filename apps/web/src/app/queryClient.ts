import { MutationCache, QueryCache, QueryClient } from "@tanstack/react-query";
import { SESSION } from "@/features/session/api/session";
import { ApiError } from "@/lib/api";

declare module "@tanstack/react-query" {
  interface Register {
    defaultError: ApiError; // everything goes through `send`, which throws nothing else
  }
}

export function createQueryClient(): QueryClient {
  // The session ended while somebody was working: show the sign-in page, and come back here after.
  const onError = (error: ApiError) => {
    if (error.status === 401) client.setQueryData(SESSION, null);
  };
  const client = new QueryClient({
    queryCache: new QueryCache({ onError }),
    mutationCache: new MutationCache({ onError }),
    defaultOptions: {
      // Without a network a request fails at once and says so. It does not wait in silence.
      mutations: { networkMode: "always" },
      queries: {
        networkMode: "always",
        staleTime: 5_000,
        // While the server is away we keep asking (`ServerAway` tells the officer). What went wrong
        // on it may pass, so that is asked for twice more; where it said no, it means no.
        retry: (failures, error) => error.isAway || (failures < 2 && error.status >= 500),
        retryDelay: (failures) => Math.min(1_000 * 2 ** failures, 10_000),
      },
    },
  });
  return client;
}
