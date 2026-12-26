import { ArrowUpIcon } from "lucide-react";
import type { KeyboardEvent, SyntheticEvent } from "react";
import { IconButton } from "@/components/IconButton";
import { Notice } from "@/components/Notice";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";

interface Props {
  examples: string[];
  isBusy: boolean; // a question is on its way, or waits for its answer
  left: number;
  problem: string | undefined;
  question: string;
  onType: (question: string) => void;
  onAsk: (question: string) => Promise<unknown>;
}

const FEW = 5; // questions left, from which on the officer is told

export function AskForm(props: Props) {
  const { examples, isBusy, left, problem, question, onType, onAsk } = props;

  /** What was typed stays until the server has it. What went wrong stands below. */
  async function send(event: SyntheticEvent) {
    event.preventDefault();
    if (isBusy || !question.trim()) return;
    await onAsk(question).then(
      () => onType(""),
      () => undefined,
    );
  }

  function onKeyDown(event: KeyboardEvent) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing)
      void send(event);
  }

  return (
    <form onSubmit={send} className="grid gap-3">
      {examples.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {examples.map((example) => (
            <Button
              key={example}
              variant="outline"
              className="rounded-full px-3.5"
              disabled={isBusy || left === 0}
              onClick={() => void onAsk(example).catch(() => undefined)}
            >
              {example}
            </Button>
          ))}
        </div>
      )}
      <div className="flex items-end gap-2">
        <Textarea
          aria-label="Your question"
          placeholder="Ask about the papers, the policy or the amounts"
          rows={1}
          maxLength={500}
          value={question}
          disabled={left === 0}
          onChange={(event) => onType(event.target.value)}
          onKeyDown={onKeyDown}
          className="max-h-40 min-h-9 resize-none rounded-2xl px-3.5 py-1.5"
        />
        <IconButton
          label="Ask"
          type="submit"
          variant="default"
          size="icon"
          busy={isBusy}
          disabled={left === 0}
          className="rounded-full"
        >
          {!isBusy && <ArrowUpIcon />}
        </IconButton>
      </div>
      {problem && <Notice tone="problem">{problem}</Notice>}
      {left <= FEW && (
        <p className="text-muted-foreground">
          {left === 0
            ? "You have no questions left for now. The limit counts the last 24 hours."
            : `You can ask ${left} more in these 24 hours.`}
        </p>
      )}
    </form>
  );
}
