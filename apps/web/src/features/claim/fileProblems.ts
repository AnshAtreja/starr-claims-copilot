import type { Schemas } from "@/lib/api";

type Problem = Schemas["FileProblem"];

interface Words {
  what: string; // follows the file's name
  todo: string;
  mayPass?: true; // the same file may be fine at another try
}

/** What is wrong with a file of a claim, and what the officer can do about it. */
export const FILE_PROBLEMS: Record<Problem, Words> = {
  damaged: {
    what: "is damaged and cannot be opened",
    todo: "Ask for a new copy, then upload the claim again.",
  },
  locked: {
    what: "is locked with a password",
    todo: "Ask for a copy without a password, then upload the claim again.",
  },
  too_long: {
    what: "has more pages than one file may have",
    todo: "Split it into files of at most 60 pages, then upload the claim again.",
  },
  too_large: {
    what: "is too large",
    todo: "Split it, or save it in a smaller size, then upload the claim again.",
  },
  wrong_type: {
    what: "is not a PDF, JPEG or PNG",
    todo: "Save it as one of these, then upload the claim again.",
  },
  not_fetched: {
    what: "could not be fetched from the link it came with",
    todo: "Try again. If the link has expired, upload the claim with its files.",
    mayPass: true,
  },
};

export function isProblem(code: unknown): code is Problem {
  return typeof code === "string" && code in FILE_PROBLEMS;
}
