import { act, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { openApp } from "@/test/app";
import { ASHA, CLAIM, queueOf } from "@/test/data";
import { outOfReach, pretendServer, refuse } from "@/test/server";

const later = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));

beforeEach(() => void vi.useFakeTimers({ shouldAdvanceTime: true }));
afterEach(() => void vi.useRealTimers());

test("while the server is away the page says so, and fills itself in when it is back", async () => {
  const server = pretendServer({ "GET /api/session": ASHA, "GET /api/claims": outOfReach });
  openApp("/");
  expect(await screen.findByText("Loading the queue")).toBeVisible();
  expect(screen.queryByRole("alert")).not.toBeInTheDocument(); // one request can get lost

  await later(1_500);
  expect(screen.getByRole("alert")).toHaveTextContent("The server does not answer. Trying again.");
  server.routes["GET /api/claims"] = queueOf(CLAIM);
  await later(2_500);
  expect(screen.getByRole("link", { name: CLAIM.external_id })).toBeVisible();
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
});

test("before anybody is signed in, too", async () => {
  pretendServer({ "GET /api/session": refuse(502, "") });
  openApp("/");
  await later(1_500);
  expect(screen.getByRole("alert")).toHaveTextContent("The server does not answer");
});

test("what goes wrong on the server is asked for twice more, and then by hand", async () => {
  const server = pretendServer({ "GET /api/session": ASHA, "GET /api/claims": refuse(500, "") });
  const { user } = openApp("/");
  await later(4_000);
  expect(screen.getByRole("alert")).toHaveTextContent("The queue could not be loaded.");
  expect(server.calls.filter(({ path }) => path === "/api/claims")).toHaveLength(3);
  server.routes["GET /api/claims"] = queueOf(CLAIM);
  await user.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByRole("link", { name: CLAIM.external_id })).toBeVisible();
});
