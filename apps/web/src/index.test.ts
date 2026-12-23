import { expect, test } from "vitest";
import css from "./index.css?raw";

/** What stands on what, and the least contrast it needs (WCAG AA): 4.5 for words, 3 for icons and
 * for the edge of a field. */
const PAIRS: [above: string, below: string, least: number][] = [
  ["destructive", "card", 4.5],
  ["destructive", "popover", 4.5],
  ["primary-foreground", "primary", 4.5],
  ["foreground", "mark-faint", 4.5],
  ["muted-foreground", "mark-faint", 4.5],
  ["ink", "mark", 4.5],
  ["ink", "paper", 4.5],
  ["input", "background", 3],
  ["input", "card", 3],
];
for (const below of ["background", "card", "popover", "muted", "secondary", "accent"]) {
  for (const words of ["foreground", "muted-foreground"]) PAIRS.push([words, below, 4.5]);
  for (const icon of ["green", "red", "amber", "blue", "violet", "teal"])
    PAIRS.push([icon, below, 3]);
}

test.each(["light", "dark"] as const)("every colour of the %s look can be read", (look) => {
  const weak = PAIRS.filter(([above, below, least]) => contrast(above, below, look) < least);
  expect(weak).toEqual([]);
});

function contrast(above: string, below: string, look: "light" | "dark"): number {
  const [a, b] = [luminance(colour(above, look)), luminance(colour(below, look))];
  return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
}

/** A colour is written as light-dark(#…, #…), as one #… for both looks, or as another one's name. */
function colour(name: string, look: "light" | "dark"): string {
  const value = new RegExp(`--color-${name}: ([^;]+);`).exec(css)?.[1] ?? "";
  const other = /^var\(--color-(.+)\)$/.exec(value)?.[1];
  if (other) return colour(other, look);
  const [light, dark = light] = value.match(/#[0-9a-f]{6}/g) ?? [];
  const found = look === "light" ? light : dark;
  if (!found) throw new Error(`index.css has no colour called ${name}`);
  return found;
}

function luminance(hex: string): number {
  const [red = 0, green = 0, blue = 0] = [1, 3, 5].map((at) => {
    const part = parseInt(hex.slice(at, at + 2), 16) / 255;
    return part <= 0.04045 ? part / 12.92 : ((part + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * red + 0.7152 * green + 0.0722 * blue;
}
