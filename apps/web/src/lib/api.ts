/** The one way to the server. Paths and types come from its OpenAPI schema (`make web-types`). */
import createClient from "openapi-fetch";
import type { components, paths } from "./api-types";
import { sentence } from "./format";

export type Schemas = components["schemas"];

export const api = createClient<paths>({
  baseUrl: window.location.origin,
  fetch: (request) => globalThis.fetch(request),
});

const UNREACHABLE = "The server cannot be reached. Check your connection and try again.";
const AWAY = "The server does not answer just now. Try again in a moment.";
const BROKEN = "Something went wrong on the server. Try again in a moment.";
const TOO_LARGE = "These files are too large together. Send at most 100 MB at once.";

export class ApiError extends Error {
  constructor(
    readonly status: number, // 0: no answer at all
    message: string,
    readonly fields: Readonly<Record<string, string>> = {}, // what is wrong, by form field
  ) {
    super(message);
  }

  /** The server is away: nothing came back, or only the web server in front of it answered. */
  get isAway(): boolean {
    return this.status === 0 || (this.status >= 502 && this.status <= 504);
  }
}

interface Answer<T> {
  data?: T;
  error?: unknown;
  response: Response;
}

/** The answer's data, or an ApiError that can be shown to the officer as it is. */
export async function send<T>(request: Promise<Answer<T>>): Promise<T> {
  let answer: Answer<T>;
  try {
    answer = await request;
  } catch {
    throw new ApiError(0, UNREACHABLE);
  }
  if (!answer.response.ok) throw toApiError(answer.response.status, answer.error);
  return answer.data as T;
}

function toApiError(status: number, body: unknown): ApiError {
  const detail = typeof body === "object" && body && "detail" in body ? body.detail : undefined;
  if (typeof detail === "string") return new ApiError(status, sentence(detail));
  if (status === 413) return new ApiError(status, TOO_LARGE); // the web server's limit, no detail
  if (status > 500) return new ApiError(status, AWAY);
  if (status === 500 || !Array.isArray(detail)) return new ApiError(status, BROKEN);
  const problems = detail as { loc: (string | number)[]; msg: string }[];
  const fields = Object.fromEntries(problems.map((p) => [String(p.loc.at(-1)), sentence(p.msg)]));
  return new ApiError(status, Object.values(fields).join(". "), fields);
}
