/** How amounts, dates and durations are written. The office is in India, so its clock is used
 * wherever the browser is; an audit trail should not depend on who looks at it. */

const OFFICE = "Asia/Kolkata";

const rupeeFormat = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
  trailingZeroDisplay: "stripIfInteger",
});
const dayFormat = new Intl.DateTimeFormat("en-IN", {
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: "UTC",
});
const weekdayFormat = new Intl.DateTimeFormat("en-IN", {
  weekday: "short",
  day: "numeric",
  month: "short",
  timeZone: "UTC",
});
const countFormat = new Intl.NumberFormat("en-IN");
const momentFormat = new Intl.DateTimeFormat("en-IN", {
  day: "numeric",
  month: "short",
  hour: "numeric",
  minute: "2-digit",
  timeZone: OFFICE,
});

const clockFormat = new Intl.DateTimeFormat("en-IN", {
  hour: "numeric",
  minute: "2-digit",
  timeZone: OFFICE,
});
const dateFormat = new Intl.DateTimeFormat("en-CA", { timeZone: OFFICE }); // 2026-12-24

/** "83767.00" is ₹83,767. */
export function rupees(amount: string | number): string {
  return rupeeFormat.format(Number(amount));
}

const CRORE = 10_000_000;
const croreFormat = new Intl.NumberFormat("en-IN", { maximumSignificantDigits: 3 });

/** For the sum of many claims: ₹19,15,37,360 is ₹19.2 crore. What is less than a crore stays exact. */
export function sumOfRupees(amount: string | number): string {
  const sum = Number(amount);
  return sum < CRORE ? rupees(sum) : `₹${croreFormat.format(sum / CRORE)} crore`;
}

/** "2026-11-21" is 21 Nov 2026. */
export function day(date: string): string {
  return dayFormat.format(new Date(`${date}T00:00:00Z`));
}

/** "2026-12-24" is Thu, 24 Dec: for days that are not long ago. */
export function weekday(date: string): string {
  return weekdayFormat.format(new Date(`${date}T00:00:00Z`));
}

/** 38020 claims are 38,020. */
export function count(number: number): string {
  return countFormat.format(number);
}

/** A moment as the office's clock shows it: 22 Dec, 9:10 pm. */
export function moment(at: string): string {
  return momentFormat.format(new Date(at));
}

/** The time alone, where the day stands above it: 9:10 pm. */
export function clock(at: string): string {
  return clockFormat.format(new Date(at));
}

/** The office's day of a moment, as a date: "2026-12-24". */
export function dateOf(at: string | number): string {
  return dateFormat.format(new Date(at));
}

/** 95 seconds is "2 min"; the two largest units are enough. */
export function duration(seconds: number): string {
  if (seconds < 60) return withUnit(Math.max(1, Math.round(seconds)), "s");
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return withUnit(minutes, "min");
  const [hours, days] = [Math.floor(minutes / 60), Math.floor(minutes / 1440)];
  if (days === 0) return pair(withUnit(hours, "h"), minutes % 60, "min");
  return pair(withUnit(days, days === 1 ? "day" : "days"), hours % 24, "h");
}

function pair(large: string, small: number, unit: string): string {
  return small ? `${large} ${withUnit(small, unit)}` : large;
}

/** No line ends between a number and its unit. */
function withUnit(number: number, unit: string): string {
  return `${number}\u00a0${unit}`;
}

export function secondsSince(at: string, now = Date.now()): number {
  return Math.max(0, (now - new Date(at).getTime()) / 1000);
}

/** A note from the rules, as an officer would write it: "INR 5,000 x 6 days" is "₹5,000 × 6 days". */
export function sentence(note: string): string {
  const text = note.replaceAll("INR ", "₹").replaceAll(" x ", " × ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** "sum_insured" is "Sum insured": good enough for any name the server may add. */
export function fromCode(code: string): string {
  return sentence(code.replaceAll("_", " ").toLowerCase());
}
