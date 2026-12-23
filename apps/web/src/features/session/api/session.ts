import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError, send, type Schemas } from "@/lib/api";

export type Me = Schemas["Me"];
export const SESSION = ["session"];

/** Who is signed in; null when nobody is. */
export function useSession() {
  return useQuery({
    queryKey: SESSION,
    staleTime: Infinity,
    queryFn: async (): Promise<Me | null> => {
      try {
        return await send(api.GET("/api/session"));
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) return null;
        throw error;
      }
    },
  });
}

export function useSignIn() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: Schemas["Credentials"]) => send(api.POST("/api/session", { body })),
    onSuccess: (me) => client.setQueryData(SESSION, me),
  });
}

export function useSignOut() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => send(api.DELETE("/api/session")),
    onSuccess: () => {
      client.setQueryData(SESSION, null); // shows the sign-in form
      // The next person must not find this one's claims.
      client.removeQueries({ predicate: ({ queryKey }) => queryKey[0] !== SESSION[0] });
    },
  });
}
