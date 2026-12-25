import { screen, waitFor } from "@testing-library/react";
import { expect, test } from "vitest";
import { openApp } from "@/test/app";
import { ASHA, CLAIM, queueOf, TOTAL_FLAG } from "@/test/data";
import { pretendServer } from "@/test/server";
import { COLUMNS, LINES } from "./components/columns";

const OTHER = { ...CLAIM, id: "c1a22222-2222-4222-8222-222222222222", external_id: "CLM-T2" };
const QUEUE = queueOf({ ...CLAIM, flags: [TOTAL_FLAG] }, OTHER);

test("each claim is shown with its draft, its amount and its flags", async () => {
  pretendServer({ "GET /api/session": ASHA, "GET /api/claims": QUEUE });
  openApp("/");
  const row = await screen.findByRole("row", { name: /CLM-T1/ });
  expect(row).toHaveTextContent("Partial");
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
  await user.type(screen.getByRole("searchbox", { name: "Claim id" }), "T1{Enter}");
  expect(router.state.location.search).toBe("?search=T1&draft=query");
  await waitFor(() => expect(server.calls.at(-1)?.query.get("search")).toBe("T1"));
  expect(server.calls.at(-1)?.query.get("page")).toBe("1");
});

// A column that is missing there would push the others out of their places on a phone or a tablet.
test.each(["open", "processing", "decided"] as const)(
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
