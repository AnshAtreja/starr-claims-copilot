import { File as FetchFile } from "node:buffer";
import { screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { openApp } from "@/test/app";
import { ASHA, CLAIM } from "@/test/data";
import { pretendServer, refuse } from "@/test/server";

// Node's fetch does not know the files and forms of jsdom, so the app gets those that belong to it.
const scan = (name: string) => new FetchFile(["%PDF"], name, { type: "application/pdf" });

async function open() {
  const { constructor } = await new Response(new URLSearchParams()).formData();
  vi.stubGlobal("FormData", constructor);
  const server = pretendServer({
    "GET /api/session": ASHA,
    [`GET /api/claims/${CLAIM.id}`]: { ...CLAIM, status: "received", draft: null },
  });
  const { user, router } = openApp("/claims/new");
  await user.type(await screen.findByLabelText("Claim id"), "CLM-T1");
  await user.type(screen.getByLabelText("Policy number"), "STH2409318");
  return { server, user, router, files: screen.getByLabelText(/choose files/) };
}

test("files chosen in several goes are sent in that order, and the claim opens", async () => {
  const { server, user, router, files } = await open();
  expect(screen.getByRole("button", { name: "Upload the claim" })).toBeDisabled();
  await user.upload(files, [scan("bill.pdf"), scan("holiday.pdf")]);
  await user.upload(files, scan("card.pdf"));
  await user.click(screen.getByRole("button", { name: "Remove holiday.pdf" }));
  server.routes["POST /api/claims"] = { id: CLAIM.id, created: true };
  await user.click(screen.getByRole("button", { name: "Upload the claim" }));
  expect(await screen.findByText("Waiting for its turn to be read.")).toBeVisible();
  expect(router.state.location.pathname).toBe(`/claims/${CLAIM.id}`);
  expect(server.sent("POST")[0]?.body).toEqual([
    ["claim_id", "CLM-T1"],
    ["policy_number", "STH2409318"],
    ["files", "bill.pdf"],
    ["files", "card.pdf"],
  ]);
});

test("a refused upload says why and keeps what was filled in", async () => {
  const { server, user, files } = await open();
  await user.upload(files, scan("bill.pdf"));
  server.routes["POST /api/claims"] = refuse(422, "file 1 is larger than 25 MB");
  await user.click(screen.getByRole("button", { name: "Upload the claim" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("File 1 is larger than 25 MB");
  expect(screen.getByLabelText("Claim id")).toHaveValue("CLM-T1");
  expect(screen.getByText("bill.pdf")).toBeVisible();
});
