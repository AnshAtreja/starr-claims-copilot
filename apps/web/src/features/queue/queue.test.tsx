import { cleanup, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, test } from "vitest";
import { openApp } from "@/test/app";
import { ASHA, CLAIM, queueOf, TOTAL_FLAG } from "@/test/data";
import { outOfReach, pretendServer } from "@/test/server";
import { COLUMNS, LINES } from "./components/columns";

const OTHER = { ...CLAIM, id: "c1a22222-2222-4222-8222-222222222222", external_id: "CLM-T2" };
const QUEUE = queueOf({ ...CLAIM, flags: [TOTAL_FLAG] }, OTHER);

beforeEach(() => localStorage.clear());

test("each claim is shown with its draft, its amount and its flags", async () => {
  pretendServer({ "GET /api/session": ASHA, "GET /api/claims": QUEUE });
  openApp("/");
  const row = await screen.findByRole("row", { name: /CLM-T1/ });
  expect(row).toHaveTextContent("Partly approved");
  expect(row).toHaveTextContent("₹60,000");
  expect(row).toHaveTextContent("Total does not match");
});

test("the arrow keys go from claim to claim and stop at the ends", async () => {
  pretendServer({ "GET /api/session": ASHA, "GET /api/claims": QUEUE });
  const { user } = openApp("/");
  const first = await screen.findByRole("link", { name: "CLM-T1" });
  const second = screen.getByRole("link", { name: "CLM-T2" });
  first.focus();
  await user.keyboard("{ArrowDown}{ArrowDown}");
  expect(second).toHaveFocus();
  await user.keyboard("{ArrowUp}");
  expect(first).toHaveFocus();
});

test("what is looked for is in the address and is asked of the server", async () => {
  const server = pretendServer({ "GET /api/session": ASHA, "GET /api/claims": QUEUE });
  const { user, router } = openApp("/?draft=query&page=2");
  await screen.findByRole("link", { name: "CLM-T1" });
  expect(server.calls.at(-1)?.query.get("page")).toBe("2");
  await user.type(screen.getByRole("searchbox", { name: "Claim id" }), "T1");
  await waitFor(() => expect(router.state.location.search).toBe("?search=T1&draft=query"));
  await waitFor(() => expect(server.calls.at(-1)?.query.get("search")).toBe("T1"));
  expect(server.calls.at(-1)?.query.get("page")).toBe("1");
});

test("the server is asked once somebody stops typing, not at every key", async () => {
  const server = pretendServer({ "GET /api/session": ASHA, "GET /api/claims": QUEUE });
  const { user } = openApp("/");
  await screen.findByRole("link", { name: "CLM-T1" });
  const searches = () => server.calls.map((call) => call.query.get("search")).filter(Boolean);
  await user.type(screen.getByRole("searchbox", { name: "Claim id" }), "CLM-T2");
  await waitFor(() => expect(searches()).toEqual(["CLM-T2"]));
});

test("a draft chosen while typing keeps what was typed, and Enter does not wait", async () => {
  pretendServer({ "GET /api/session": ASHA, "GET /api/claims": QUEUE });
  const { user, router } = openApp("/");
  const box = await screen.findByRole("searchbox", { name: "Claim id" });
  await user.type(box, "T2");
  await user.selectOptions(screen.getByRole("combobox", { name: "Draft" }), "query");
  await waitFor(() => expect(router.state.location.search).toBe("?search=T2&draft=query"));
  await user.clear(box);
  await user.type(box, "T1{Enter}");
  expect(router.state.location.search).toBe("?search=T1&draft=query");
});

test("showing all claims again also empties the search box", async () => {
  const nothing = { ...QUEUE, items: [], total: 0 };
  pretendServer({ "GET /api/session": ASHA, "GET /api/claims": nothing });
  const { user, router } = openApp("/?search=T9");
  await user.click(await screen.findByRole("button", { name: "Show them all" }));
  expect(router.state.location.search).toBe("");
  expect(screen.getByRole("searchbox", { name: "Claim id" })).toHaveValue("");
});

test("claims to decide never stand in the list of the decided ones", async () => {
  const server = pretendServer({ "GET /api/session": ASHA, "GET /api/claims": QUEUE });
  const { user } = openApp("/");
  await screen.findByRole("link", { name: CLAIM.external_id });
  server.routes["GET /api/claims"] = outOfReach;
  await user.click(screen.getByRole("button", { name: /^Decided/ }));
  expect(await screen.findByText("Loading the queue")).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: CLAIM.external_id })).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "To decide 2" })).toBeInTheDocument();
});

test("the officer chooses how many claims a page has, and finds it so the next time", async () => {
  const server = pretendServer({
    "GET /api/session": ASHA,
    "GET /api/claims": { ...QUEUE, total: 120 },
  });
  const { user, router } = openApp("/?page=6");
  const choice = await screen.findByRole("combobox", { name: "Claims per page" });
  expect(screen.getByText("51 to 60 of 120")).toBeVisible();
  await user.selectOptions(choice, "25");
  expect(router.state.location.search).toBe("?page=3"); // the 51st claim is still at the top
  expect(screen.getByText("51 to 75 of 120")).toBeVisible();
  await waitFor(() => expect(server.calls.at(-1)?.query.get("page_size")).toBe("25"));

  cleanup();
  openApp("/");
  expect(await screen.findByRole("combobox", { name: "Claims per page" })).toHaveValue("25");
});

test("a short list has no pages to choose", async () => {
  pretendServer({ "GET /api/session": ASHA, "GET /api/claims": QUEUE });
  openApp("/");
  await screen.findByRole("link", { name: "CLM-T1" });
  expect(screen.queryByRole("combobox", { name: "Claims per page" })).not.toBeInTheDocument();
});

test("a decision that the core system did not take stands out in the list", async () => {
  const { items, ...rest } = queueOf(CLAIM);
  const listed = items.map((item) => ({ ...item, status: "sync_retrying", given_up: true }));
  pretendServer({ "GET /api/session": ASHA, "GET /api/claims": { ...rest, items: listed } });
  openApp("/?view=decided");
  expect(await screen.findByText("Did not take it")).toBeVisible();
});

// A column that is missing there would push the others out of their places on a phone or a tablet.
test.each(["open", "processing", "decided", "deleted"] as const)(
  "each column of the %s view has its place where there is no room for columns",
  (view) => {
    const [phone, tablet] = LINES[view]
      .split(" md:")
      .map((lines) => lines.match(/[a-z]+(?=[_'])/g));
    for (const { area, className = "" } of COLUMNS[view]) {
      if (!className.includes("sr-only")) expect(phone).toContain(area);
      if (!className.includes("max-columns:sr-only")) expect(tablet).toContain(area);
    }
  },
);

test("the deleted claims are a list of their own, offered once there are any", async () => {
  const queue = queueOf(CLAIM);
  const server = pretendServer({ "GET /api/session": ASHA, "GET /api/claims": queue });
  const { user } = openApp("/");
  await screen.findByRole("link", { name: "CLM-T1" });
  expect(screen.queryByRole("button", { name: /Deleted/ })).not.toBeInTheDocument();
  cleanup();

  const counts = { ...queue.counts, deleted: 1 };
  server.routes["GET /api/claims"] = { ...queue, counts };
  const again = openApp("/");
  await user.click(await screen.findByRole("button", { name: "Deleted 1" }));
  expect(again.router.state.location.search).toBe("?view=deleted");
  await waitFor(() => expect(server.calls.at(-1)?.query.get("view")).toBe("deleted"));
  expect(await screen.findByRole("table", { name: /Deleted claims/ })).toBeVisible();
});
