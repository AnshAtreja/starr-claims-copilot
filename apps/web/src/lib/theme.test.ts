import { act, renderHook } from "@testing-library/react";
import { expect, test } from "vitest";
import { useTheme } from "./theme";

test("the look an officer chooses is kept, and can go back to the computer's", () => {
  const page = document.documentElement;
  const { result } = renderHook(useTheme);
  expect(result.current.theme).toBe("system");
  act(() => result.current.choose("dark"));
  expect(page).toHaveAttribute("data-theme", "dark");
  expect(localStorage.getItem("theme")).toBe("dark");
  act(() => result.current.choose("system"));
  expect(page).not.toHaveAttribute("data-theme");
  expect(localStorage.getItem("theme")).toBeNull();
});
