import { File as FetchFile } from "node:buffer";
import { screen, waitFor } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { openApp } from "@/test/app";
import { ASHA, CLAIM } from "@/test/data";
import { pretendServer, refuse } from "@/test/server";

// Node's fetch does not know the files and forms of jsdom, so the app gets those that belong to it.
const scan = (name: string) => new FetchFile(["%PDF"], name, { type: "application/pdf" });

const ownFormData = FormData;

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
  const send = screen.getByRole("button", { name: "Upload the claim" });
  server.routes["POST /api/claims"] = refuse(422, { files: "bill.pdf is larger than 25 MB" });
  await user.click(send);
  await waitFor(() => expect(files).toHaveAccessibleDescription("Bill.pdf is larger than 25 MB"));
  expect(files).toHaveFocus();
  server.routes["POST /api/claims"] = refuse(503, "The server takes no new claims now");
  await user.click(send);
  expect(await screen.findByRole("alert")).toHaveTextContent("The server takes no new claims now");
  expect(screen.getByLabelText("Claim id")).toHaveValue("CLM-T1");
  expect(screen.getByText("bill.pdf")).toBeVisible();
});

test("a claim id of spaces is asked for in plain words, beside its field", async () => {
  const { server, user, files } = await open();
  await user.upload(files, scan("bill.pdf"));
  const words = "String should have at least 1 character";
  server.routes["POST /api/claims"] = refuse(422, { claim_id: words });
  await user.click(screen.getByRole("button", { name: "Upload the claim" }));
  const field = screen.getByLabelText("Claim id");
  await waitFor(() => expect(field).toHaveFocus());
  expect(field).toHaveAccessibleDescription(/Enter the claim's id, of at most 64 characters\.$/);
  expect(screen.queryByText(words)).not.toBeInTheDocument();
});

test("whoever leaves with files that are not uploaded is asked first", async () => {
  const { user, router, files } = await open();
  vi.stubGlobal("FormData", ownFormData); // React looks into the form of the dialog with it
  await user.upload(files, scan("bill.pdf"));
  await user.click(screen.getByRole("link", { name: "Metrics" }));
  await user.click(await screen.findByRole("button", { name: "Stay here" }));
  expect(router.state.location.pathname).toBe("/claims/new");
  expect(await screen.findByText("bill.pdf")).toBeVisible();
  await user.click(screen.getByRole("link", { name: "Metrics" }));
  await user.click(await screen.findByRole("button", { name: "Leave" }));
  await waitFor(() => expect(router.state.location.pathname).toBe("/metrics"));
});
