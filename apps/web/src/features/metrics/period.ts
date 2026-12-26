import { weekday } from "@/lib/format";
import type { Metrics } from "./api/metrics";

/** Where the days would be too narrow to tell apart. */
export const inWeeks = (days: number) => days > 31;

/** 30 is "30 days", and 91 is "13 weeks". */
export function period(days: number): string {
  return inWeeks(days) ? `${days / 7} weeks` : `${days} days`;
}

export interface Slot {
  name: string;
  received: number;
  decided: number;
}

/** One for each day, or one for each week. */
export function slotsOf(days: Metrics["daily"]): Slot[] {
  if (!inWeeks(days.length)) {
    return days.map(({ day, ...counts }) => ({ name: weekday(day), ...counts }));
  }
  const slots: Slot[] = [];
  for (let first = 0; first < days.length; first += 7) {
    const week = days.slice(first, first + 7);
    slots.push({
      name: `Week from ${weekday(week[0]?.day ?? "")}`,
      received: week.reduce((sum, { received }) => sum + received, 0),
      decided: week.reduce((sum, { decided }) => sum + decided, 0),
    });
  }
  return slots;
}
