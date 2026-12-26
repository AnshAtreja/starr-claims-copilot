import { vi } from "vitest";

export interface Call {
  method: string;
  path: string;
  query: URLSearchParams;
  body: unknown;
}
type Handler = (call: Call) => object;
type Route = object | Handler;

const isHandler = (route: Route): route is Handler => typeof route === "function";

/** Answers in place of the API: "GET /api/claims" to its answer, or to a function of the call. The
 * routes can be changed later in a test, and every call that was made is in `calls`. */
export function pretendServer(routes: Record<string, Route>) {
  const calls: Call[] = [];
  vi.stubGlobal("fetch", async (request: Request) => {
    const { pathname, searchParams } = new URL(request.url);
    const body = await read(request);
    const call = { method: request.method, path: pathname, query: searchParams, body };
    calls.push(call);
    const route = routes[`${call.method} ${call.path}`] ?? refuse(404, `No route: ${pathname}`);
    const answer = isHandler(route) ? route(call) : route;
    return answer instanceof Response ? answer.clone() : Response.json(answer);
  });
  return { routes, calls, sent: (method: string) => calls.filter((c) => c.method === method) };
}

/** JSON as it is; a form as its fields in order, a file by its name. */
async function read(request: Request): Promise<unknown> {
  if (request.headers.get("content-type")?.startsWith("multipart/form-data")) {
    const fields = [...(await request.formData())];
    return fields.map(([field, value]) => [field, typeof value === "string" ? value : value.name]);
  }
  const text = await request.text();
  return text ? JSON.parse(text) : null;
}

export const done = new Response(null, { status: 204 });

/** The request goes out and nothing comes back. */
export const outOfReach = (): never => {
  throw new TypeError("Failed to fetch");
};

export function refuse(status: number, detail: string | Record<string, string>): Response {
  const problems = (fields: Record<string, string>) =>
    Object.entries(fields).map(([field, msg]) => ({ loc: ["body", field], msg }));
  return Response.json(
    { detail: typeof detail === "string" ? detail : problems(detail) },
    { status },
  );
}
