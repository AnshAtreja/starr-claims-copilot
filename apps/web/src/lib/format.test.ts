import { expect, test } from "vitest";
import { day, duration, moment, rupees, sentence, sumOfRupees } from "./format";

test("amounts are grouped the Indian way, with paise only when there are any", () => {
  expect(rupees("83767.00")).toBe("₹83,767");
  expect(rupees("139300")).toBe("₹1,39,300");
  expect(rupees("1234567.5")).toBe("₹12,34,567.50");
});

test("the sum of many claims is written in crores, and below one crore to the rupee", () => {
  expect(sumOfRupees("9999999.00")).toBe("₹99,99,999");
  expect(sumOfRupees("19153736.00")).toBe("₹1.92 crore");
  expect(sumOfRupees("3987654321")).toBe("₹399 crore");
});

test("a date stays the same day wherever the browser is, and a moment is on India's clock", () => {
  expect(day("2026-11-21")).toBe("21 Nov 2026");
  expect(moment("2026-12-22T20:10:00Z")).toBe("23 Dec, 1:40 am");
});

test.each([
  [0.2, "1 s"],
  [59, "59 s"],
  [95, "2 min"],
  [3600, "1 h"],
  [5_430, "1 h 31 min"],
  [86_400, "1 day"],
  [4 * 86_400 + 3 * 3600, "4 days 3 h"],
])("%d seconds is %s", (seconds, words) => {
  expect(duration(seconds).replaceAll("\u00a0", " ")).toBe(words);
});

test("a duration can go on in the next line, but not between a number and its unit", () => {
  expect(duration(4 * 86_400 + 3 * 3600)).toBe("4\u00a0days 3\u00a0h");
});

test("a note from the rules reads as a sentence", () => {
  expect(sentence("limit INR 5,000 x 6 days")).toBe("Limit ₹5,000 × 6 days");
});
