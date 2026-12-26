import { expect, test } from "vitest";
import { ApiError, send } from "./api";

async function problem(status: number, error: unknown): Promise<ApiError> {
  const answer = Promise.resolve({ error, response: new Response(null, { status }) });
  const thrown: unknown = await send(answer).catch((reason: unknown) => reason);
  if (!(thrown instanceof ApiError)) throw new Error("no ApiError was thrown");
  return thrown;
}

test("the server's own words are shown", async () => {
  const error = await problem(409, { detail: "this claim is already decided" });
  expect(error.message).toBe("This claim is already decided");
});

test("files over the web server's limit get a message that says what to do", async () => {
  const error = await problem(413, "");
  expect(error.message).toBe("These files are too large together. Send at most 100 MB at once.");
});

test("an answer without words of its own is the server's problem", async () => {
  const [broken, away] = [await problem(500, ""), await problem(502, "")];
  expect(broken.message).toMatch(/^Something went wrong on the server/);
  expect(away.message).toMatch(/^The server does not answer just now/);
  expect([broken.isAway, away.isAway]).toEqual([false, true]);
});

test("a form's problems are kept by field", async () => {
  const detail = [{ loc: ["body", "claim_id"], msg: "field required" }];
  expect((await problem(422, { detail })).fields).toEqual({ claim_id: "Field required" });
});
