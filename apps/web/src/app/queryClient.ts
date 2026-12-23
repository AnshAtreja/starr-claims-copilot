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
      queries: {
        staleTime: 5_000,
        // Asking again helps when the server was busy or away, not when it said no.
        retry: (failures, error) => failures < 2 && (error.status === 0 || error.status >= 500),
      },
    },
  });
  return client;
}
