import { duration, rupees } from "@/lib/format";

interface Kind {
  show: (value: number) => string;
  less: string; // what it is called when the number has gone down
  more: string;
  better: "less" | "more";
}

/** How a number is written, and compared with the one before. */
export const KINDS = {
  time: { show: duration, less: "Faster", more: "Slower", better: "less" },
  money: { show: rupees, less: "Less", more: "More", better: "less" },
  share: {
    show: (share) => `${Math.round(share * 100)}%`,
    less: "Fewer",
    more: "More",
    better: "more",
  },
} satisfies Record<string, Kind>;
