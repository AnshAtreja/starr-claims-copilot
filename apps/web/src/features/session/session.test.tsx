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

test("a password can be read while it is typed, and is hidden again when it is sent", async () => {
  pretendServer({
    "GET /api/session": nobody,
    "POST /api/session": refuse(401, "Wrong username or password"),
  });
  const { user } = openApp("/");
  const password = await screen.findByLabelText("Password");
  const show = screen.getByRole("button", { name: "Show password" });
  await user.type(password, "a gues");
  expect(password).toHaveAttribute("type", "password");

  await user.click(show);
  expect(show).toHaveAttribute("aria-pressed", "true");
  expect(password).toHaveAttribute("type", "text");
  expect(password).toHaveAttribute("spellcheck", "false"); // some send what they check away
  await user.click(show);
  expect(password).toHaveAttribute("type", "password");

  await user.click(show);
  await user.type(screen.getByLabelText("Username"), "asha");
  await user.type(password, "s{Enter}");
  expect(await screen.findByRole("alert")).toHaveTextContent("Wrong username or password");
  expect(password).toHaveValue("a guess");
  expect(password).toHaveAttribute("type", "password");
});

test("signing out shows the sign-in form and leaves nothing of the queue behind", async () => {
  pretendServer({
    "GET /api/session": ASHA,
    "DELETE /api/session": done,
    "GET /api/claims": queueOf(CLAIM),
  });
  const { user } = openApp("/");
  await screen.findByRole("link", { name: "CLM-T1" });
  await user.click(screen.getByRole("button", { name: "Your account" }));
  expect(await screen.findByText(ASHA.name)).toBeVisible();
  await user.click(screen.getByRole("menuitem", { name: "Sign out" }));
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
