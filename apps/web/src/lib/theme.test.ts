import { screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { openApp } from "@/test/app";
import { pretendServer, refuse } from "@/test/server";
import { switchTheme } from "./theme";

const page = document.documentElement;
const computerIsSetTo = (look: "light" | "dark") =>
  vi.stubGlobal("matchMedia", () => ({ matches: look === "dark" }));

afterEach(() => {
  localStorage.clear();
  delete page.dataset.theme;
});

test.each([
  ["light", "dark"],
  ["dark", "light"],
] as const)("on a %s computer the switch leads to the %s look, and is remembered", (set, other) => {
  computerIsSetTo(set);
  switchTheme();
  expect(page).toHaveAttribute("data-theme", other);
  expect(localStorage.getItem("theme")).toBe(other);
});

test("whoever switches back follows the computer again", () => {
  computerIsSetTo("light");
  switchTheme();
  switchTheme();
  expect(page).not.toHaveAttribute("data-theme");
  expect(localStorage.getItem("theme")).toBeNull();
});

test("a look that was chosen stays when the computer changes to it, and can be left", () => {
  computerIsSetTo("light");
  switchTheme();
  computerIsSetTo("dark"); // in the evening
  expect(page).toHaveAttribute("data-theme", "dark");
  switchTheme();
  expect(page).toHaveAttribute("data-theme", "light");
});

test("one press is enough, and nobody has to sign in for it", async () => {
  computerIsSetTo("light");
  pretendServer({ "GET /api/session": refuse(401, "Not signed in") });
  const { user } = openApp("/");
  await user.click(await screen.findByRole("button", { name: /Dark mode/ }));
  expect(page).toHaveAttribute("data-theme", "dark");
});
