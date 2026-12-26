import type { ReactNode, SubmitEvent } from "react";
import { AlertDialog } from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";

interface Props {
  isOpen: boolean;
  title: string; // the question
  about: ReactNode; // what follows from a yes
  yes: string; // what it does, as on the button that led here
  no?: string;
  busy?: boolean;
  onYes: () => void;
  onNo: () => void;
  children?: ReactNode; // what has to be said with the yes
}

/** Asks once more before a step that takes something back or away. */
export function Confirm(props: Props) {
  const { isOpen, title, about, yes, no = "Cancel", busy = false, onYes, onNo, children } = props;

  function submit(event: SubmitEvent) {
    event.preventDefault();
    event.stopPropagation(); // React hands it on to a form that the dialog was opened from
    onYes();
  }

  return (
    <AlertDialog isOpen={isOpen} onClose={onNo} title={title} about={about}>
      <form onSubmit={submit} className="grid gap-5">
        {children}
        <div className="flex flex-wrap justify-end gap-2">
          <Button variant="outline" onClick={onNo}>
            {no}
          </Button>
          <Button type="submit" busy={busy}>
            {yes}
          </Button>
        </div>
      </form>
    </AlertDialog>
  );
}
