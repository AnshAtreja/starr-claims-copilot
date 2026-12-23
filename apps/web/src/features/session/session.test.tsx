import { screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { openApp } from "@/test/app";
import { ASHA, CLAIM, queueOf } from "@/test/data";
import { done, pretendServer, refuse } from "@/test/server";

const nobody = refuse(401, "Not signed in");

test("a wrong password is refused, and the right one leads to the page that was asked for", async () => {
  const server = pretendServer({
    "GET /api/session": nobody,
    "POST /api/session": refuse(401, "Wrong username or password"),
    "GET /api/claims": queueOf(CLAIM),
  });
  const { user } = openApp("/");
  await user.type(await screen.findByLabelText("Username"), "asha");
  await user.type(screen.getByLabelText("Password"), "a guess{Enter}");
  expect(await screen.findByRole("alert")).toHaveTextContent("Wrong username or password");

  server.routes["POST /api/session"] = ASHA;
  await user.click(screen.getByRole("button", { name: "Sign in" }));
  expect(await screen.findByRole("link", { name: "CLM-T1" })).toBeVisible();
  expect(server.sent("POST").at(-1)?.body).toEqual({ username: "asha", password: "a guess" });
});

test("signing out shows the sign-in form and leaves nothing of the queue behind", async () => {
  pretendServer({
    "GET /api/session": ASHA,
    "DELETE /api/session": done,
    "GET /api/claims": queueOf(CLAIM),
  });
  const { user } = openApp("/");
  await screen.findByRole("link", { name: "CLM-T1" });
  await user.click(screen.getByRole("button", { name: "Sign out" }));
  expect(await screen.findByLabelText("Password")).toBeVisible();
  expect(screen.queryByText("CLM-T1")).not.toBeInTheDocument();
});

test("a session that ends while somebody works leads to the sign-in form", async () => {
  const server = pretendServer({ "GET /api/session": ASHA, "GET /api/claims": queueOf(CLAIM) });
  const { user } = openApp("/");
  await screen.findByRole("link", { name: "CLM-T1" });
  server.routes["GET /api/claims"] = nobody;
  await user.click(screen.getByRole("button", { name: /Decided/ }));
  expect(await screen.findByLabelText("Password")).toBeVisible();
});
