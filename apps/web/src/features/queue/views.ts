import type { View } from "./api/queue";

/** The lists of the queue, in the order in which they are offered. */
export const VIEW_NAMES: Record<View, string> = {
  open: "To decide",
  processing: "Being read",
  decided: "Decided",
  deleted: "Deleted",
};

export const VIEWS = Object.keys(VIEW_NAMES) as View[];
